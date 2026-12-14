"""
HTTP request controllers and routing for Olivia AI backend.
"""

import mimetypes
from pathlib import Path
from urllib.parse import urlparse

from backend.core.config import (
    ALLOWED_MODEL_IDS,
    ALLOWED_STATIC_EXTENSIONS,
    AVAILABLE_MODELS,
    MAX_FILES_PER_REQUEST,
    MAX_MESSAGE_CHARS,
    STATIC_DIR,
    get_gemini_config,
)
from backend.core.security import (
    apply_security_headers,
    chat_rate_limiter,
    get_client_ip,
)
from backend.services.gemini_service import GeminiAPIError, call_gemini
from backend.services.offline_service import generate_offline_reply


def handle_health_request(handler):
    """Handle GET /health liveness probe."""
    handler._send_json(200, {"status": "healthy"})


def handle_status_request(handler):
    """Handle GET /api/status request."""
    api_key, model = get_gemini_config()
    mode = "gemini" if api_key else "offline"

    handler._send_json(200, {
        "status": "ok",
        "mode": mode,
        "model": model,
        "available_models": AVAILABLE_MODELS,
    })


def handle_chat_request(handler, body_data):
    """Handle POST /api/chat request with rate limiting, strict validation, and error mapping."""
    client_ip = get_client_ip(handler)
    allowed, retry_after = chat_rate_limiter.check(client_ip)
    if not allowed:
        handler._send_json(
            429,
            {"error": f"Too many requests. Please wait {retry_after} seconds and try again."},
            extra_headers={"Retry-After": str(retry_after)},
        )
        return

    try:
        raw_message = body_data.get("message", "")
        if not isinstance(raw_message, str):
            handler._send_json(400, {"error": "Field 'message' must be a string."})
            return
        message = raw_message.strip()
        if len(message) > MAX_MESSAGE_CHARS:
            handler._send_json(
                400,
                {"error": f"Message exceeds maximum length of {MAX_MESSAGE_CHARS:,} characters."},
            )
            return

        history = body_data.get("history", [])
        if not isinstance(history, list):
            history = []

        files = body_data.get("files", [])
        if not isinstance(files, list):
            handler._send_json(400, {"error": "Field 'files' must be a list."})
            return
        if len(files) > MAX_FILES_PER_REQUEST:
            handler._send_json(
                400,
                {"error": f"At most {MAX_FILES_PER_REQUEST} files can be attached per message."},
            )
            return

        raw_client_key = body_data.get("api_key", "")
        client_api_key = raw_client_key.strip() if isinstance(raw_client_key, str) else ""

        raw_model = body_data.get("model", "")
        requested_model = raw_model.strip() if isinstance(raw_model, str) else ""

        env_api_key, default_model = get_gemini_config()
        api_key = client_api_key or env_api_key

        if requested_model:
            if requested_model not in ALLOWED_MODEL_IDS:
                handler._send_json(400, {"error": "Unsupported model requested."})
                return
            model = requested_model
        else:
            model = default_model

        if not message and not files:
            handler._send_json(400, {"error": "Message or attachment is required."})
            return

        if not api_key:
            reply = generate_offline_reply(message, history)
            handler._send_json(200, {"reply": reply, "mode": "offline", "model": "offline"})
            return

        try:
            reply = call_gemini(api_key, model, message, history, files)
            handler._send_json(200, {"reply": reply, "mode": "gemini", "model": model})
        except GeminiAPIError as exc:
            print(f"[Warning] Gemini API failed (HTTP {exc.status_code}): {exc}")
            extra = {"Retry-After": "5"} if exc.status_code == 429 else None
            handler._send_json(
                exc.status_code,
                {"error": str(exc), "mode": "gemini", "model": model},
                extra_headers=extra,
            )
        except Exception as exc:
            print(f"[Warning] Unexpected Gemini failure: {type(exc).__name__}")
            handler._send_json(
                502,
                {"error": "An unexpected error occurred while contacting the AI service.", "mode": "gemini", "model": model},
            )

    except Exception as exc:
        print(f"[Error] Chat request: {type(exc).__name__}")
        handler._send_json(400, {"error": "Invalid request"})


def serve_static_file(handler, path_str: str):
    """Serve allowlisted static files from frontend directory with security headers."""
    clean_path = urlparse(path_str).path
    if clean_path in ("", "/"):
        clean_path = "/Trandinck.html"

    rel_parts = [part for part in clean_path.lstrip("/").split("/") if part]
    # Block hidden files/dotfiles and traversal segments
    if any(part.startswith(".") or part == ".." for part in rel_parts):
        handler._send_json(403, {"error": "Forbidden"})
        return

    try:
        static_root = STATIC_DIR.resolve()
        resolved_path = (static_root / Path(*rel_parts)).resolve() if rel_parts else (static_root / "Trandinck.html").resolve()
        if not resolved_path.is_relative_to(static_root):
            handler._send_json(403, {"error": "Forbidden"})
            return
    except Exception:
        handler._send_json(400, {"error": "Bad Request"})
        return

    requested_ext = Path(clean_path).suffix.lower()
    if requested_ext and requested_ext not in ALLOWED_STATIC_EXTENSIONS:
        handler._send_json(404, {"error": "Not found"})
        return

    if not resolved_path.is_file():
        if requested_ext:
            handler._send_json(404, {"error": "Not found"})
            return
        resolved_path = static_root / "Trandinck.html"

    if not resolved_path.is_file() or resolved_path.suffix.lower() not in ALLOWED_STATIC_EXTENSIONS:
        handler._send_json(404, {"error": "Not found"})
        return

    explicit_types = {
        ".html": "text/html",
        ".css": "text/css",
        ".js": "application/javascript",
        ".json": "application/json",
        ".svg": "image/svg+xml",
    }
    ext = resolved_path.suffix.lower()
    mime_type = explicit_types.get(ext) or mimetypes.guess_type(str(resolved_path))[0] or "application/octet-stream"
    is_text = mime_type.startswith("text/") or mime_type in ("application/javascript", "application/json", "image/svg+xml")
    content_type = f"{mime_type}; charset=utf-8" if is_text else mime_type

    try:
        content = resolved_path.read_bytes()
        handler.send_response(200)
        if not getattr(handler, "_applies_security_headers_in_end_headers", False):
            apply_security_headers(handler)
        handler.send_header("Content-Type", content_type)
        handler.send_header("Content-Length", str(len(content)))
        if ext == ".html":
            handler.send_header("Cache-Control", "no-cache")
        else:
            handler.send_header("Cache-Control", "public, max-age=300")
        handler.end_headers()
        handler.wfile.write(content)
    except (BrokenPipeError, ConnectionResetError, TimeoutError):
        pass
    except Exception as exc:
        print(f"[Error] Static file: {type(exc).__name__}")
        handler._send_json(500, {"error": "Internal Server Error"})
