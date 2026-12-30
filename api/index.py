"""
Vercel Python Serverless Function Entrypoint
Exposes the FastAPI application from backend/app/main.py for Vercel deployment.
"""

import os
import sys

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend"))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

# Ensure KERAS_HOME points to writable /tmp on Vercel read-only filesystem
os.environ.setdefault("KERAS_HOME", "/tmp/.keras")

from app.main import app  # noqa: E402, F401
