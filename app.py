"""Compatibility import for `uvicorn app:app` and the package implementation."""

from app.main import app

__all__ = ["app"]
