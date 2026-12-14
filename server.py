"""
Olivia AI - Hardened Modular Web Server
"""

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from backend.api.controllers import (
    handle_chat_request,
    handle_health_request,
    handle_status_request,
    serve_static_file,
)
from backend.core.config import (
    MAX_REQUEST_SIZE,
    SOCKET_TIMEOUT_SECONDS,
    get_server_bind,
    load_dotenv,
)
from backend.core.security import apply_security_headers

# Load local overrides first, then .env (without overwriting OS env vars)
ROOT_DIR = Path(__file__).resolve().parent
load_dotenv(ROOT_DIR / ".env.local")
load_dotenv(ROOT_DIR / ".env")


class SafeThreadingHTTPServer(ThreadingHTTPServer):
    """Threading HTTP server hardened for reliable restarts and clean shutdowns."""

    allow_reuse_address = True
    daemon_threads = True
    request_queue_size = 64


class OliviaHandler(BaseHTTPRequestHandler):
    """HTTP Request Handler for Olivia AI."""

    server_version = "OliviaAI"
    sys_version = ""

    def setup(self):
        """Enforce socket timeout on every connection to prevent slowloris/hung threads."""
        super().setup()
        self.connection.settimeout(SOCKET_TIMEOUT_SECONDS)

    def _send_json(self, status: int, body: dict, extra_headers: dict | None = None):
        """Send JSON response with security headers and safe disconnect handling."""
        try:
            encoded = json.dumps(body).encode("utf-8")
            self.send_response(status)
            apply_security_headers(self)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(encoded)))
            if extra_headers:
                for k, v in extra_headers.items():
                    self.send_header(k, v)
            self.end_headers()
            self.wfile.write(encoded)
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            pass

    def _read_json_body(self) -> dict | None:
        """Validate Content-Length and parse JSON object payload safely."""
        raw_len = self.headers.get("Content-Length")
        if raw_len is None:
            self._send_json(400, {"error": "Missing Content-Length header"})
            return None
        try:
            content_length = int(raw_len)
        except ValueError:
            self._send_json(400, {"error": "Invalid Content-Length header"})
            return None
        if content_length <= 0:
            self._send_json(400, {"error": "Empty or invalid request body"})
            return None
        if content_length > MAX_REQUEST_SIZE:
            self._send_json(413, {"error": "Request entity too large"})
            return None

        try:
            raw_body = self.rfile.read(content_length)
            body_data = json.loads(raw_body.decode("utf-8"))
        except TimeoutError:
            self._send_json(408, {"error": "Request timed out while reading body"})
            return None
        except (json.JSONDecodeError, UnicodeDecodeError):
            self._send_json(400, {"error": "Invalid JSON payload"})
            return None

        if not isinstance(body_data, dict):
            self._send_json(400, {"error": "JSON body must be an object"})
            return None
        return body_data

    def do_GET(self):
        """Handle GET requests."""
        path = urlparse(self.path).path
        if path == "/health":
            handle_health_request(self)
        elif path == "/api/status":
            handle_status_request(self)
        elif path.startswith("/api/"):
            self._send_json(404, {"error": "API endpoint not found"})
        else:
            serve_static_file(self, path)

    def do_POST(self):
        """Handle POST requests."""
        path = urlparse(self.path).path
        if path == "/api/chat":
            body_data = self._read_json_body()
            if body_data is not None:
                handle_chat_request(self, body_data)
        else:
            self._send_json(404, {"error": "Endpoint not found"})

    def do_PUT(self):
        self._send_json(405, {"error": "Method not allowed"})

    def do_DELETE(self):
        self._send_json(405, {"error": "Method not allowed"})

    def do_PATCH(self):
        self._send_json(405, {"error": "Method not allowed"})

    def log_message(self, format, *args):
        """Custom clean logging format."""
        print(f"[{self.log_date_time_string()}] {self.client_address[0]} - {format % args}")


def run_server(host=None, port=None):
    """Start the Hardened Threading HTTP Server."""
    default_host, default_port = get_server_bind()
    bind_host = host or default_host
    bind_port = port or default_port

    httpd = SafeThreadingHTTPServer((bind_host, bind_port), OliviaHandler)
    display_host = "127.0.0.1" if bind_host in ("0.0.0.0", "") else bind_host
    print("==================================================")
    print(f"  Olivia AI Server is running at http://{display_host}:{bind_port}")
    print(f"  Bound interface: {bind_host}:{bind_port}")
    print("  Press Ctrl+C to stop the server.")
    print("==================================================")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down server gracefully...")
    finally:
        httpd.server_close()


if __name__ == "__main__":
    run_server()
