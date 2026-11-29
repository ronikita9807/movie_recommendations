class AppError(Exception):
    """Base class for domain errors; mapped to HTTP responses in apps.main."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class NotFoundError(AppError):
    """Requested object does not exist (HTTP 404)."""


class ObjectExistsException(AppError):
    """Object with the same unique key already exists (HTTP 400)."""

    def __str__(self) -> str:
        return f"Object already exists, details: {self.message}"


class ConflictError(AppError):
    """Operation conflicts with the current state (HTTP 409)."""


class ForbiddenError(AppError):
    """The caller is known but not allowed to do this (HTTP 403)."""
