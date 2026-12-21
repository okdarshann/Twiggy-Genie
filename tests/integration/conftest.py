"""PostgreSQL integration fixtures. They DESTROY data in TEST_DATABASE_URL only."""
import os
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from dotenv import dotenv_values
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parents[2]


def _setting(name: str) -> str | None:
    return os.environ.get(name) or dotenv_values(ROOT / ".env").get(name)


@pytest.fixture(scope="session")
def database_url():
    url = _setting("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL is not set; PostgreSQL tests skipped")
    name = make_url(url).database or ""
    main_url = _setting("DATABASE_URL")
    if not name.endswith("_test") or (main_url and make_url(main_url).database == name):
        pytest.exit("Refusing to run: TEST_DATABASE_URL must be a separate *_test database", 2)

    patch = pytest.MonkeyPatch()
    patch.setenv("DATABASE_URL", url)
    patch.setenv("JWT_SECRET", "test-only-secret-not-used-anywhere-else-000")
    for key, value in {"JWT_ALGORITHM": "HS256", "JWT_ISSUER": "test-issuer",
                       "JWT_AUDIENCE": "test-audience"}.items():
        patch.setenv(key, value)

    engine = create_engine(url)
    with engine.begin() as connection:
        connection.execute(text("DROP SCHEMA public CASCADE"))
        connection.execute(text("CREATE SCHEMA public"))
    engine.dispose()
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "backend/migrations"))
    config.attributes["url"] = url
    command.upgrade(config, "head")
    yield url, config
    patch.undo()


@pytest.fixture
def session(database_url):
    from app.database.base import Base
    from app.database.session import get_engine, get_session_factory

    tables = ", ".join(t.name for t in Base.metadata.sorted_tables)
    with get_engine().begin() as connection:
        connection.execute(text(f"TRUNCATE {tables} CASCADE"))
    with get_session_factory()() as db:
        yield db


@pytest.fixture
def client(session):
    from app.main import create_app

    with TestClient(create_app()) as test_client:
        yield test_client


@pytest.fixture
def shop(client, session):
    """API client over a small synthetic catalogue, frozen at noon IST."""
    from commerce_helpers import NOON, seed, use_time

    seed(session)
    use_time(client, NOON)
    return client
