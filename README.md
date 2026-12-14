# Olivia AI

A clean web-based AI chatbot built with Python's standard library and a modern HTML/CSS/JS frontend.

## Features
- **Gemini API integration** (`gemini-3.5-flash-lite` via REST API) when `GEMINI_API_KEY` is configured
- **Offline fallback mode** so you can chat and test the UI immediately without an API key
- **Zero third-party dependencies** — runs directly on Python 3

## Quick Start

1. *(Optional)* Copy `.env.example` to `.env` and add your Gemini API key:
   ```env
   GEMINI_API_KEY=your_api_key_here
   ```
   Or set it in PowerShell:
   ```powershell
   $env:GEMINI_API_KEY = "your_api_key_here"
   ```

2. Run the server:
   ```powershell
   python server.py
   ```

3. Open [http://127.0.0.1:8000](http://127.0.0.1:8000) in your browser.
