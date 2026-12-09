"""Vercel Python entrypoint (ASGI).

The interactive UI is the React SPA served by ``api.main:app`` (local / Render).
Vercel’s Python runtime cannot host long-running research jobs or the full stack;
this module only satisfies Vercel’s required ``app`` export and points operators
at the real runtime.
"""

from __future__ import annotations

import os

from fastapi import FastAPI
from fastapi.responses import HTMLResponse, RedirectResponse

app = FastAPI(title="Signal Desk", docs_url=None, redoc_url=None)


@app.get("/", response_model=None)
def home():
    target = os.getenv("SIGNALDESK_APP_URL", os.getenv("STREAMLIT_APP_URL", "")).strip()
    if target:
        return RedirectResponse(url=target, status_code=307)
    return HTMLResponse(
        content="""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <title>Signal Desk</title>
  <style>
    body { font-family: Georgia, serif; max-width: 42rem; margin: 3rem auto; padding: 0 1rem; line-height: 1.5; color: #1a1a1a; }
    code { background: #f4f4f4; padding: 0.1rem 0.35rem; }
    a { color: #0b57d0; }
  </style>
</head>
<body>
  <h1>Signal Desk</h1>
  <p>
    The primary UI is a <strong>React</strong> desk served by FastAPI
    (<code>uvicorn api.main:app</code>). Vercel’s Python runtime only runs
    short-lived ASGI functions, so the full dashboard is not hosted on this URL.
  </p>
  <p>Run locally:</p>
  <pre><code>pip install -r requirements.txt
cd frontend &amp;&amp; npm install &amp;&amp; npm run build
uvicorn api.main:app --reload --port 8000</code></pre>
  <p>
    For a public demo, deploy on Render (see <code>render.yaml</code>), then set
    <code>SIGNALDESK_APP_URL</code> on this Vercel project to redirect here.
  </p>
</body>
</html>""",
        status_code=200,
    )


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "ui": "react", "entrypoint": "api.main:app"}
