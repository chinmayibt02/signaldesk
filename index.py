"""Vercel Python entrypoint (ASGI).

Signal Desk's interactive UI is Streamlit and needs a persistent server
(Streamlit Community Cloud, Render, Railway, or local `streamlit run`).
Vercel serverless Python cannot host Streamlit. This module only satisfies
Vercel's required `app` export and points operators at the real runtime.
"""

from __future__ import annotations

import os

from fastapi import FastAPI
from fastapi.responses import HTMLResponse, RedirectResponse

app = FastAPI(title="Signal Desk", docs_url=None, redoc_url=None)


@app.get("/", response_model=None)
def home():
    target = os.getenv("STREAMLIT_APP_URL", "").strip()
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
    This repository is a <strong>Streamlit</strong> research desk. Vercel’s Python
    runtime only runs short-lived ASGI/WSGI functions, so the full dashboard is not
    hosted on this URL.
  </p>
  <p>Run locally:</p>
  <pre><code>pip install -r requirements.txt
streamlit run streamlit_app.py</code></pre>
  <p>
    For a public demo, deploy <code>streamlit_app.py</code> on
    <a href="https://share.streamlit.io/">Streamlit Community Cloud</a>
    or Render (see <code>render.yaml</code>), then set
    <code>STREAMLIT_APP_URL</code> on this Vercel project to redirect here.
  </p>
</body>
</html>""",
        status_code=200,
    )


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "ui": "streamlit", "entrypoint": "streamlit_app.py"}
