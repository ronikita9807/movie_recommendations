from collections.abc import Iterator

import pytest
from alembic import command
from alembic.autogenerate.api import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, text
from testcontainers.community.postgres import PostgresContainer

from apps.mappers import init_all_mappers
from apps.shared.infra.persistence.database.base import Base
from apps.tests.integration_tests.conftest import alembic_config

pytestmark = pytest.mark.integration


@pytest.fixture
def empty_database_url(postgres: PostgresContainer) -> Iterator[str]:
    """A separate empty database, so the roundtrip does not touch the API tests'."""
    admin = create_engine(postgres.get_connection_url(), isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.execute(text("DROP DATABASE IF EXISTS migrations_test"))
        connection.execute(text("CREATE DATABASE migrations_test"))
    admin.dispose()
    url = postgres.get_connection_url().rsplit("/", 1)[0] + "/migrations_test"
    yield url


def test_migrations_upgrade_downgrade_upgrade(empty_database_url: str) -> None:
    config = alembic_config(empty_database_url)

    command.upgrade(config, "head")
    command.downgrade(config, "base")
    command.upgrade(config, "head")


def test_models_match_migrated_schema(database_url: str) -> None:
    init_all_mappers()
    engine = create_engine(database_url)
    with engine.connect() as connection:
        diff = compare_metadata(MigrationContext.configure(connection), Base.metadata)
    engine.dispose()

    assert diff == []
