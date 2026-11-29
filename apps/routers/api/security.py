import secrets
from collections.abc import Callable
from typing import Annotated

from fastapi import HTTPException, Security, status
from fastapi.security import APIKeyHeader

API_KEY_HEADER = "X-API-Key"

_api_key_header = APIKeyHeader(
    name=API_KEY_HEADER,
    description="API key, configured on the server via the API_KEY env variable",
    auto_error=False,  # return our own 401 instead of FastAPI's default 403
)


def make_api_key_guard(get_expected_key: Callable[[], str]) -> Callable[..., None]:
    """Build a dependency that rejects requests without a valid X-API-Key.

    The expected key is read lazily (per request), so importing the app does not
    require the API_KEY setting.
    """

    def verify_api_key(
        api_key: Annotated[str | None, Security(_api_key_header)],
    ) -> None:
        expected = get_expected_key()
        if api_key is None or not secrets.compare_digest(
            api_key.encode(), expected.encode()
        ):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or missing API key",
                headers={"WWW-Authenticate": API_KEY_HEADER},
            )

    return verify_api_key
