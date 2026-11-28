from sqlalchemy.exc import IntegrityError

# PostgreSQL SQLSTATE codes, see https://www.postgresql.org/docs/current/errcodes-appendix.html
UNIQUE_VIOLATION = "23505"
FOREIGN_KEY_VIOLATION = "23503"


def is_violation(error: IntegrityError, sqlstate: str) -> bool:
    return getattr(error.orig, "pgcode", None) == sqlstate
