"""WSGI entrypoint for Flask application."""

import logging
import threading

from app.flask_app import create_flask_app

app = create_flask_app()


def _background_seed_if_needed() -> None:
    try:
        from scripts.seed_db import DEFAULT_CSV_PATH, seed_from_csv

        if DEFAULT_CSV_PATH.is_file():
            seed_from_csv(DEFAULT_CSV_PATH, limit=5000, batch_size=1000)
    except Exception as exc:
        logging.getLogger(__name__).warning("Background CSV seed skipped/failed: %s", exc)


threading.Thread(target=_background_seed_if_needed, daemon=True).start()
