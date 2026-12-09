"""Legacy ASGI export for tooling that expects ``app`` at the repo root.

Vercel Services use ``api.main:app`` via ``vercel.json`` (service ``signaldesk``).
Local / Render: ``uvicorn api.main:app``.
"""

from api.main import app

__all__ = ["app"]
