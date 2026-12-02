"""HTTP client of our API, used by the bot.

The bot has no business logic and no database access: everything goes through
the same endpoints as any other client, with the X-API-Key header. Responses
are parsed into the API's own DTOs, so the contract is defined in one place.
"""

from typing import Any
from urllib.parse import quote
from uuid import UUID

import httpx
from pydantic import TypeAdapter

from apps.movies.core.ports.dto.movie import MovieDTO
from apps.users.core.ports.dto.telegram_account import (
    TelegramAccountDTO,
    TelegramLoginDTO,
)
from apps.watchlists.core.domain.watchlist_entry import WatchStatus
from apps.watchlists.core.ports.dto.text_import import (
    ImportPreviewDTO,
    WatchlistBulkAddedDTO,
)
from apps.watchlists.core.ports.dto.watchlist import WatchlistItemDTO, WatchlistPageDTO

# Parsing a list calls Claude: up to 90 s per attempt, one retry
# (ClaudeTitleExtractor), then the line parser.
IMPORT_TIMEOUT_SECONDS = 200

_MOVIES = TypeAdapter(list[MovieDTO])
_ACCOUNTS = TypeAdapter(list[TelegramAccountDTO])


class ApiError(Exception):
    """The API could not be reached or answered with an unexpected error."""


class NoAccessError(ApiError):
    """The Telegram user has no invite (HTTP 403)."""


class NotFoundError(ApiError):
    """User, movie or watchlist entry does not exist (HTTP 404)."""


class AlreadyExistsError(ApiError):
    """The object already exists (HTTP 400), e.g. the username is invited."""


class MoviesApiClient:
    def __init__(self, http: httpx.AsyncClient) -> None:
        # base_url and the X-API-Key header are configured on `http`.
        self._http = http

    async def login(
        self, telegram_id: int, telegram_username: str | None, first_name: str
    ) -> TelegramLoginDTO:
        body = {
            "telegramId": telegram_id,
            "telegramUsername": telegram_username,
            "firstName": first_name,
        }
        data = await self._request("POST", "/telegram/login", json=body)
        return TelegramLoginDTO.model_validate(data)

    async def search_by_name(self, name: str, limit: int) -> list[MovieDTO]:
        # The name is a path segment: "/" or "?" in it must not break the URL.
        path = f"/movies/by_name/{quote(name, safe='')}"
        data = await self._request("GET", path, params={"limit": limit})
        return _MOVIES.validate_python(data)

    async def search_by_description(self, query: str, limit: int) -> list[MovieDTO]:
        data = await self._request(
            "GET", "/movies/search", params={"q": query, "limit": limit}
        )
        return _MOVIES.validate_python(data)

    async def get_movie(self, movie_id: UUID) -> MovieDTO:
        return MovieDTO.model_validate(
            await self._request("GET", f"/movies/{movie_id}")
        )

    async def get_watchlist_item(
        self, user_id: UUID, movie_id: UUID
    ) -> WatchlistItemDTO | None:
        try:
            data = await self._request("GET", f"/users/{user_id}/watchlist/{movie_id}")
        except NotFoundError:
            return None
        return WatchlistItemDTO.model_validate(data)

    async def set_status(
        self, user_id: UUID, movie_id: UUID, status: WatchStatus
    ) -> WatchlistItemDTO:
        data = await self._request(
            "PUT",
            f"/users/{user_id}/watchlist/{movie_id}",
            json={"status": status.value},
        )
        return WatchlistItemDTO.model_validate(data)

    async def remove(self, user_id: UUID, movie_id: UUID) -> None:
        await self._request("DELETE", f"/users/{user_id}/watchlist/{movie_id}")

    async def rate(self, user_id: UUID, movie_id: UUID, score: int) -> WatchlistItemDTO:
        data = await self._request(
            "PUT", f"/users/{user_id}/ratings/{movie_id}", json={"score": score}
        )
        return WatchlistItemDTO.model_validate(data)

    async def list_watchlist(
        self, user_id: UUID, status: WatchStatus | None, limit: int, offset: int
    ) -> WatchlistPageDTO:
        params: dict[str, str | int] = {"limit": limit, "offset": offset}
        if status is not None:
            params["status"] = status.value
        data = await self._request("GET", f"/users/{user_id}/watchlist", params=params)
        return WatchlistPageDTO.model_validate(data)

    async def import_text(self, user_id: UUID, text: str) -> ImportPreviewDTO:
        data = await self._request(
            "POST",
            f"/users/{user_id}/watchlist/import",
            json={"text": text},
            timeout=IMPORT_TIMEOUT_SECONDS,
        )
        return ImportPreviewDTO.model_validate(data)

    async def add_many(
        self, user_id: UUID, movie_ids: list[UUID], status: WatchStatus
    ) -> WatchlistBulkAddedDTO:
        body = {"movieIds": [str(m) for m in movie_ids], "status": status.value}
        data = await self._request(
            "POST", f"/users/{user_id}/watchlist/bulk", json=body
        )
        return WatchlistBulkAddedDTO.model_validate(data)

    async def invite(self, telegram_username: str) -> None:
        await self._request(
            "POST", "/telegram-accounts", json={"telegramUsername": telegram_username}
        )

    async def list_accounts(self) -> list[TelegramAccountDTO]:
        return _ACCOUNTS.validate_python(
            await self._request("GET", "/telegram-accounts")
        )

    async def revoke(self, telegram_account_id: UUID) -> None:
        await self._request("DELETE", f"/telegram-accounts/{telegram_account_id}")

    # Any: parsed JSON of any shape; each caller validates it into its DTO.
    async def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        try:
            response = await self._http.request(method, path, **kwargs)
        except httpx.TransportError as error:
            raise ApiError(f"API is unreachable: {error}") from error
        if response.status_code == httpx.codes.FORBIDDEN:
            raise NoAccessError(response.text)
        if response.status_code == httpx.codes.NOT_FOUND:
            raise NotFoundError(response.text)
        if response.status_code == httpx.codes.BAD_REQUEST:
            raise AlreadyExistsError(response.text)
        if response.is_error:
            raise ApiError(
                f"{method} {path} -> {response.status_code}: {response.text}"
            )
        if response.status_code == httpx.codes.NO_CONTENT:
            return None
        return response.json()
