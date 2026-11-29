"""SQLAlchemy engine, session factory, and FastAPI dependency."""

from collections.abc import Generator

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings

_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None


def _normalize_db_url(url: str) -> str:
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url[len("postgres://") :]
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url[len("postgresql://") :]
    return url


def get_engine(database_url: str | None = None) -> Engine:
    """Create or return the cached SQLAlchemy engine."""
    global _engine
    if database_url is not None:
        return create_engine(_normalize_db_url(database_url), pool_pre_ping=True)
    if _engine is None:
        settings = get_settings()
        _engine = create_engine(_normalize_db_url(settings.database_url), pool_pre_ping=True)
    return _engine


def get_session_factory(database_url: str | None = None) -> sessionmaker[Session]:
    """Return sessionmaker bound to engine."""
    global _session_factory
    if database_url is not None:
        return sessionmaker(
            bind=get_engine(database_url),
            autocommit=False,
            autoflush=False,
            expire_on_commit=False,
        )
    if _session_factory is None:
        _session_factory = sessionmaker(
            bind=get_engine(),
            autocommit=False,
            autoflush=False,
            expire_on_commit=False,
        )
    return _session_factory


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a database session."""
    factory = get_session_factory()
    db = factory()
    try:
        yield db
    finally:
        db.close()
