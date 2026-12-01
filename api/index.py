"""Vercel serverless entry for every /api/... request (see "rewrites" in vercel.json).

Files under api/ are always deployed as Vercel Functions, whatever Framework Preset the Vercel project uses.
Without this file a project set to "Other" deploys only the static public/ folder, every /api call returns
Vercel's own 404 (NOT_FOUND), and the District/Block/Village dropdowns stay empty.
"""
import os
import sys

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (os.path.join(_ROOT, "backend"), _ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from main import app  # noqa: E402,F401  (FastAPI ASGI app; it routes on the original /api/... path)
