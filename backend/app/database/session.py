from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_database_settings


@lru_cache
def get_engine() -> Engine:
    url = get_database_settings().database_url.get_secret_value()
    # hide_parameters keeps emails and password hashes out of error logs.
    return create_engine(url, pool_pre_ping=True, hide_parameters=True)


@lru_cache
def get_session_factory() -> sessionmaker[Session]:
    return sessionmaker(get_engine(), expire_on_commit=False)


def get_db() -> Iterator[Session]:
    with get_session_factory()() as session:
        yield session


def check_database(session: Session) -> None:
    session.execute(text("SELECT 1"))


@contextmanager
def transaction(session: Session) -> Iterator[None]:
    """Commit on success, roll back on any error.

    Works with SQLAlchemy autobegin: the request's authentication query has usually already
    started a transaction, so this never calls session.begin().
    """
    try:
        yield
        session.commit()
    except BaseException:
        session.rollback()
        raise
