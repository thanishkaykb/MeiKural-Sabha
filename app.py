"""Entry point for Vercel (and any host that looks for app.py in the project root).

Vercel finds the FastAPI instance named `app` here. Locally you can also run:
    uvicorn app:app --reload
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "backend"))

from main import app  # noqa: E402,F401
