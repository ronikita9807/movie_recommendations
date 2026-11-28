from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker


class NoActiveTransactionError(RuntimeError):
    pass


class DatabaseSessionManager:
    """Owns the engine and hands out one session per unit of work.

    The current session lives in a ContextVar, so every request (each runs in
    its own context, also for sync endpoints executed in the threadpool) gets
    its own session; sessions are never shared between threads.
    """

    def __init__(self, url: str) -> None:
        self._engine = create_engine(url, pool_pre_ping=True)
        self._session_factory = sessionmaker(
            bind=self._engine, autoflush=False, expire_on_commit=False
        )
        self._current: ContextVar[Session | None] = ContextVar(
            "db_session", default=None
        )

    @property
    def session(self) -> Session:
        session = self._current.get()
        if session is None:
            raise NoActiveTransactionError(
                "No active DB session: wrap the call in transaction()"
            )
        return session

    @property
    def in_transaction(self) -> bool:
        return self._current.get() is not None

    @contextmanager
    def transaction(self) -> Iterator[None]:
        if self.in_transaction:
            # Join the outer unit of work; it owns commit/rollback.
            yield
            return

        session = self._session_factory()
        token = self._current.set(session)
        try:
            yield
            session.commit()
        except BaseException:
            session.rollback()
            raise
        finally:
            self._current.reset(token)
            session.close()

    def dispose(self) -> None:
        self._engine.dispose()
