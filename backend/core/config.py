"""
Configuration and environment variables for Olivia AI.
"""

import os
from pathlib import Path

# Paths
BASE_DIR = Path(__file__).resolve().parent.parent.parent
STATIC_DIR = BASE_DIR / "frontend"

# Gemini Config
DEFAULT_MODEL = "gemini-3.5-flash-lite"
AVAILABLE_MODELS = [
    {"id": "gemini-3.5-flash-lite", "label": "Gemini 3.5 Flash Lite"},
    {"id": "gemini-4-hydrogen", "label": "Gemini 4 Hydrogen"},
    {"id": "gemini-4-neon", "label": "Gemini 4 Neon"},
    {"id": "gemini-4-carbon", "label": "Gemini 4 Carbon"},
]
ALLOWED_MODEL_IDS = {m["id"] for m in AVAILABLE_MODELS}

# Security & Request Limits
MAX_IMAGE_SIZE = 20 * 1024 * 1024  # 20 MB
MAX_REQUEST_SIZE = 30 * 1024 * 1024  # 30 MB
MAX_HISTORY_MESSAGES = 20
MAX_MESSAGE_CHARS = 32_000
MAX_FILES_PER_REQUEST = 5
MAX_TEXT_FILE_CHARS = 100_000
SOCKET_TIMEOUT_SECONDS = 30

# Rate Limiting (per IP)
RATE_LIMIT_REQUESTS = 30
RATE_LIMIT_WINDOW_SECONDS = 60

ALLOWED_IMAGE_MIME_TYPES = {
    "image/png",
    "image/jpeg",
    "image/jpg",
    "image/webp",
}

ALLOWED_STATIC_EXTENSIONS = {
    ".html",
    ".css",
    ".js",
    ".json",
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".svg",
    ".ico",
    ".woff",
    ".woff2",
}


def load_dotenv(env_path: Path):
    """Load environment variables from .env file without overriding existing env vars."""
    if not env_path.is_file():
        return

    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue

        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")

        if key and key not in os.environ:
            os.environ[key] = value


def get_gemini_config():
    """Retrieve validated Gemini API key and model."""
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if api_key in ("your_api_key_here", "REPLACE_ME"):
        api_key = ""
    model = os.environ.get("GEMINI_MODEL", DEFAULT_MODEL).strip()
    if model not in ALLOWED_MODEL_IDS:
        model = DEFAULT_MODEL
    return api_key, model


def get_server_bind() -> tuple[str, int]:
    """Return (host, port) for the local server. Defaults to localhost for safety."""
    host = os.environ.get("HOST", "127.0.0.1").strip() or "127.0.0.1"
    raw_port = os.environ.get("PORT", "8000").strip()
    try:
        port = int(raw_port)
        if not (1 <= port <= 65535):
            port = 8000
    except ValueError:
        port = 8000
    return host, port
