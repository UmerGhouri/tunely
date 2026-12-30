"""ASGI entry point for production servers, e.g. in Docker:

    uvicorn tunely.server.asgi:app --host 0.0.0.0 --port 8851

Settings come from environment variables (see ``config.py`` and ``tunely.settings``).
"""

from .app import create_app

app = create_app()
