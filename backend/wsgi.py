"""WSGI entrypoint for Flask application."""

from app.flask_app import create_flask_app

app = create_flask_app()
