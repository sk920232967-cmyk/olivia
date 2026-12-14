"""
Gemini REST API integration service with robust error handling, retries, and image parsing.
"""

import base64
import json
import time
import urllib.error
import urllib.request

from backend.core.config import (
    ALLOWED_IMAGE_MIME_TYPES,
    MAX_FILES_PER_REQUEST,
    MAX_HISTORY_MESSAGES,
    MAX_IMAGE_SIZE,
    MAX_MESSAGE_CHARS,
    MAX_TEXT_FILE_CHARS,
)
from backend.core.prompts import SYSTEM_PROMPT


class GeminiAPIError(RuntimeError):
    """Structured error raised when Gemini API rejects or fails a request."""

    def __init__(self, message: str, status_code: int = 502):
        super().__init__(message)
        self.status_code = status_code


def _format_gemini_http_error(status_code: int, detail: str) -> GeminiAPIError:
    """Return a clean, safe error message without leaking raw provider metadata."""
    err_msg = ""
    try:
        parsed = json.loads(detail)
        err_msg = str(parsed.get("error", {}).get("message", "")).strip()
    except ValueError:
        err_msg = ""

    if status_code == 401:
        return GeminiAPIError(
            "Gemini API key is invalid or unauthorized. Please update GEMINI_API_KEY in .env and restart the server.",
            status_code=401,
        )
    if status_code == 403:
        return GeminiAPIError(
            "Gemini API access denied (403). Please check your API key permissions in Google AI Studio.",
            status_code=403,
        )
    if status_code == 429:
        return GeminiAPIError(
            "Gemini API rate limit reached. Please wait a few seconds and try again.",
            status_code=429,
        )
    if status_code == 400:
        safe_msg = err_msg[:240] if err_msg else "Invalid request sent to Gemini API."
        return GeminiAPIError(f"Bad request (400): {safe_msg}", status_code=400)
    if status_code >= 500:
        return GeminiAPIError(
            f"Gemini service is temporarily unavailable (HTTP {status_code}). Please try again shortly.",
            status_code=503,
        )
    safe_msg = err_msg[:240] if err_msg else f"Upstream API error (HTTP {status_code})."
    return GeminiAPIError(safe_msg, status_code=502)


def call_gemini(api_key: str, model: str, message: str, history: list, files: list = None) -> str:
    """Send chat history, messages, and files to the Gemini REST API."""
    if len(message) > MAX_MESSAGE_CHARS:
        raise GeminiAPIError(
            f"Message is too long (max {MAX_MESSAGE_CHARS:,} characters).",
            status_code=400,
        )

    files = files or []
    if len(files) > MAX_FILES_PER_REQUEST:
        raise GeminiAPIError(
            f"Too many attachments (max {MAX_FILES_PER_REQUEST} files per message).",
            status_code=400,
        )

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

    contents: list[dict] = []

    for item in history[-MAX_HISTORY_MESSAGES:]:
        if not isinstance(item, dict):
            continue

        role = "model" if item.get("role") == "assistant" else "user"
        text_content = str(item.get("text", "")).strip()[:MAX_MESSAGE_CHARS]

        if text_content:
            if contents and contents[-1]["role"] == role:
                contents[-1]["parts"].append({"text": text_content})
            else:
                contents.append({
                    "role": role,
                    "parts": [{"text": text_content}]
                })

    user_parts = []

    for file in files:
        if not isinstance(file, dict):
            continue

        fname = str(file.get("name", "uploaded_file"))[:160]
        fdata = file.get("data", "")

        if not isinstance(fdata, str):
            continue

        if fdata.startswith("data:"):
            try:
                header, encoded = fdata.split(",", 1)
                mime_type = header.split(":")[1].split(";")[0].lower()

                if not mime_type.startswith("image/"):
                    user_parts.append({"text": f"[Uploaded file: {fname}]"})
                    continue

                if mime_type not in ALLOWED_IMAGE_MIME_TYPES:
                    raise GeminiAPIError(
                        f"Unsupported image format: {mime_type}",
                        status_code=400,
                    )

                decoded = base64.b64decode(encoded, validate=True)
                if len(decoded) > MAX_IMAGE_SIZE:
                    raise GeminiAPIError(
                        f"Image exceeds the 20 MB limit: {fname}",
                        status_code=400,
                    )

                user_parts.append({
                    "inline_data": {
                        "mime_type": mime_type,
                        "data": encoded
                    }
                })
            except GeminiAPIError:
                raise
            except (ValueError, IndexError) as exc:
                raise GeminiAPIError(
                    f"Invalid image attachment: {fname}",
                    status_code=400,
                ) from exc
        else:
            user_parts.append({"text": f"[File: {fname}]\n{fdata[:MAX_TEXT_FILE_CHARS]}"})

    user_parts.append({"text": message or "Please analyze the uploaded file(s)."})

    if contents and contents[-1]["role"] == "user":
        contents[-1]["parts"].extend(user_parts)
    else:
        contents.append({
            "role": "user",
            "parts": user_parts
        })

    payload = {
        "system_instruction": {
            "parts": [{"text": SYSTEM_PROMPT}]
        },
        "contents": contents,
        "generationConfig": {
            "temperature": 0.7,
            "maxOutputTokens": 4096
        }
    }

    encoded_payload = json.dumps(payload).encode("utf-8")

    # Retry once on transient 503/504 upstream errors
    data = None
    for attempt in range(2):
        request = urllib.request.Request(
            url,
            data=encoded_payload,
            headers={
                "Content-Type": "application/json",
                "x-goog-api-key": api_key
            },
            method="POST"
        )
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                data = json.loads(response.read().decode("utf-8"))
            break
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            if exc.code in (503, 504) and attempt == 0:
                time.sleep(1.0)
                continue
            raise _format_gemini_http_error(exc.code, detail) from exc
        except (urllib.error.URLError, TimeoutError) as exc:
            if attempt == 0:
                time.sleep(0.5)
                continue
            raise GeminiAPIError(
                "Could not reach Gemini API due to a network timeout or connection error.",
                status_code=503,
            ) from exc

    if not isinstance(data, dict):
        raise GeminiAPIError("Invalid response received from Gemini API.", status_code=502)

    candidates = data.get("candidates", [])
    if not candidates:
        block_reason = data.get("promptFeedback", {}).get("blockReason")
        if block_reason:
            raise GeminiAPIError(
                f"Request was blocked by safety filters ({block_reason}).",
                status_code=400,
            )
        raise GeminiAPIError("Gemini returned no response.", status_code=502)

    parts = candidates[0].get("content", {}).get("parts", [])
    reply = "".join(part.get("text", "") for part in parts).strip()

    if not reply:
        raise GeminiAPIError("Gemini returned an empty response.", status_code=502)

    return reply
