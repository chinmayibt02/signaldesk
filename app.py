"""Vercel-compatible ASGI export + Streamlit compatibility note.

Vercel prefers `app.py` and requires a top-level `app` ASGI object.
The interactive Signal Desk UI is Streamlit; run that with:

    streamlit run streamlit_app.py

Do not use `streamlit run app.py` for new setups — this module is the
Vercel landing page, not the Streamlit dashboard.
"""

from index import app

__all__ = ["app"]
