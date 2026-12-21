from alembic import context
from sqlalchemy import create_engine, pool

from app import models  # noqa: F401  (registers tables)
from app.core.config import get_database_settings
from app.database.base import Base

OPTIONS = {"target_metadata": Base.metadata, "compare_type": True,
           "compare_server_default": True}


def database_url() -> str:
    return (context.config.attributes.get("url")
            or get_database_settings().database_url.get_secret_value())


if context.is_offline_mode():
    context.configure(url=database_url(), literal_binds=True, **OPTIONS)
    with context.begin_transaction():
        context.run_migrations()
else:
    engine = create_engine(database_url(), poolclass=pool.NullPool)
    with engine.connect() as connection:
        context.configure(connection=connection, **OPTIONS)
        with context.begin_transaction():
            context.run_migrations()
