import threading
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from apps.shared.infra.persistence.database.session import (
    DatabaseSessionManager,
    NoActiveTransactionError,
)


@pytest.fixture
def db(tmp_path: Path) -> Iterator[DatabaseSessionManager]:
    # Transaction semantics are dialect-independent: a SQLite file is enough here.
    url = f"sqlite:///{tmp_path / 'test.db'}"
    setup = create_engine(url)
    with setup.begin() as connection:
        connection.execute(text("CREATE TABLE items (name TEXT)"))
    setup.dispose()
    manager = DatabaseSessionManager(url)
    yield manager
    manager.dispose()


def _insert(db: DatabaseSessionManager, name: str) -> None:
    db.session.execute(text("INSERT INTO items VALUES (:name)"), {"name": name})


def _names(db: DatabaseSessionManager) -> list[str]:
    with db.transaction():
        return list(db.session.scalars(text("SELECT name FROM items ORDER BY name")))


def test_transaction_success_commits(db: DatabaseSessionManager) -> None:
    with db.transaction():
        _insert(db, "a")

    assert _names(db) == ["a"]


def test_transaction_error_rolls_back_and_reraises(db: DatabaseSessionManager) -> None:
    with pytest.raises(ValueError), db.transaction():
        _insert(db, "a")
        raise ValueError("boom")

    assert _names(db) == []


def test_nested_transaction_joins_outer_one(db: DatabaseSessionManager) -> None:
    with pytest.raises(ValueError), db.transaction():
        with db.transaction():
            _insert(db, "inner")
        # The inner block must not have committed on its own.
        raise ValueError("outer fails")

    assert _names(db) == []


def test_session_outside_transaction_raises(db: DatabaseSessionManager) -> None:
    with pytest.raises(NoActiveTransactionError):
        _ = db.session


def test_concurrent_transactions_get_separate_sessions(
    db: DatabaseSessionManager,
) -> None:
    both_inside = threading.Barrier(2)

    def session_in_transaction() -> Session:
        with db.transaction():
            both_inside.wait(timeout=5)
            return db.session

    with ThreadPoolExecutor(max_workers=2) as pool:
        first, second = pool.map(lambda _: session_in_transaction(), range(2))

    assert first is not second
