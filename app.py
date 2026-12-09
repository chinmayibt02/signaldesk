"""Compatibility launcher for Streamlit.

Prefer:

    streamlit run streamlit_app.py

This file keeps older `streamlit run app.py` commands working.
Vercel uses `index:app` (see pyproject.toml), not this launcher.
"""

from app.main import run

run()
