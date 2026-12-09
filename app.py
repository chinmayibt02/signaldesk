"""Vercel-compatible ASGI export.

Vercel prefers ``app.py`` and requires a top-level ``app`` ASGI object.
The interactive Signal Desk UI is the React SPA served by FastAPI locally/Render:

    uvicorn api.main:app --reload --port 8000

This module re-exports the Vercel landing page from ``index.py``, not the full desk.
"""

from index import app

__all__ = ["app"]
