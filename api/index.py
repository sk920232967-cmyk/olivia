"""
Vercel Python serverless adapter for Olivia AI (hardened).
"""

import json
import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse

# Project root
PROJECT_ROOT = Path(__file__).resolve().parent.parent

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

# Backend imports
from backend.api.controllers import (
    handle_chat_request,
    handle_health_request,
    handle_status_request,
    serve_static_file,
)
from backend.core.config import MAX_REQUEST_SIZE, load_dotenv
from backend.core.security import apply_security_headers, get_allowed_cors_origin

# Load local environment variables if available
load_dotenv(PROJECT_ROOT / ".env.local")
load_dotenv(PROJECT_ROOT / ".env")


class handler(BaseHTTPRequestHandler):
    """Vercel-compatible hardened HTTP handler for Olivia AI."""

    server_version = "OliviaAI"
    sys_version = ""
    _applies_security_headers_in_end_headers = True

    def end_headers(self):
        """Add security headers and strict same-origin/allowlisted CORS headers."""
        apply_security_headers(self)

        origin = self.headers.get("Origin")
        request_host = self.headers.get("Host")
        allowed_origin = get_allowed_cors_origin(origin, request_host)
        if allowed_origin:
            self.send_header("Access-Control-Allow-Origin", allowed_origin)
            self.send_header("Vary", "Origin")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")

        super().end_headers()

    def send_json(self, status, data, extra_headers=None):
        """Send JSON response."""
        encoded = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(encoded)))
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(encoded)

    def _send_json(self, status, data, extra_headers=None):
        """Alias used by shared backend controllers."""
        self.send_json(status, data, extra_headers=extra_headers)

    def do_OPTIONS(self):
        """Handle CORS preflight requests."""
        origin = self.headers.get("Origin")
        request_host = self.headers.get("Host")
        if origin and not get_allowed_cors_origin(origin, request_host):
            self.send_json(403, {"error": "Origin not allowed"})
            return
        self.send_response(204)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self):
        """Handle GET requests."""
        path = urlparse(self.path).path

        try:
            if path == "/health":
                handle_health_request(self)
                return

            if path == "/api/status":
                handle_status_request(self)
                return

            if path.startswith("/api/"):
                self.send_json(404, {"error": "API endpoint not found"})
                return

            if path == "/":
                path = "/Trandinck.html"

            serve_static_file(self, path)

        except Exception:
            self.send_json(500, {"error": "Internal server error"})

    def do_POST(self):
        """Handle POST requests."""
        path = urlparse(self.path).path

        if path != "/api/chat":
            self.send_json(404, {"error": "Endpoint not found"})
            return

        try:
            raw_len = self.headers.get("Content-Length")
            if raw_len is None:
                self.send_json(400, {"error": "Missing Content-Length header"})
                return
            try:
                content_length = int(raw_len)
            except ValueError:
                self.send_json(400, {"error": "Invalid Content-Length header"})
                return

            if content_length > MAX_REQUEST_SIZE:
                self.send_json(413, {"error": "Request entity too large"})
                return

            if content_length <= 0:
                self.send_json(400, {"error": "Empty request body"})
                return

            raw_body = self.rfile.read(content_length)

            try:
                body_data = json.loads(raw_body.decode("utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError):
                self.send_json(400, {"error": "Invalid JSON payload"})
                return

            if not isinstance(body_data, dict):
                self.send_json(400, {"error": "JSON body must be an object"})
                return

            handle_chat_request(self, body_data)

        except Exception:
            self.send_json(500, {"error": "Chat request failed"})

    def do_PUT(self):
        self.send_json(405, {"error": "Method not allowed"})

    def do_DELETE(self):
        self.send_json(405, {"error": "Method not allowed"})

    def do_PATCH(self):
        self.send_json(405, {"error": "Method not allowed"})

    def log_message(self, format, *args):
        """Suppress default request logging."""
        pass
