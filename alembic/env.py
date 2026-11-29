from logging.config import fileConfig

from alembic import context
from sqlalchemy import MetaData, engine_from_config, pool

from apps.mappers import init_all_mappers
from apps.shared.infra.persistence.database.base import Base
from apps.shared.settings import get_database_settings

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Single source of truth for the DB URL: DATABASE_URL env / .env (see Settings).
# "%" must be escaped for configparser interpolation.
config.set_main_option(
    "sqlalchemy.url", get_database_settings().database_url.replace("%", "%%")
)


def get_decl_meta() -> MetaData:
    init_all_mappers()
    return Base.metadata


target_metadata = get_decl_meta()


def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")
    context.configure(url=url, target_metadata=target_metadata, literal_binds=True)

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
