import asyncio
import json
from collections.abc import Callable
from uuid import uuid4

import httpx
import pytest

from apps.bot.api_client import ApiError, MoviesApiClient, NoAccessError
from apps.watchlists.core.domain.watchlist_entry import WatchStatus

MOVIE = {
    "movieId": str(uuid4()),
    "releaseYear": 1997,
    "title": "Titanic",
    "origin": "American",
    "director": "James Cameron",
    "cast": "Leonardo DiCaprio",
    "genre": "drama",
    "wikiPage": "https://en.wikipedia.org/wiki/Titanic",
    "plot": "A ship.",
    "kind": "movie",
    "titleRu": None,
    "overviewRu": None,
    "tmdbId": None,
    "imdbId": None,
    "tmdbRating": None,
    "seasonsCount": None,
}


def _client(
    handler: Callable[[httpx.Request], httpx.Response],
) -> MoviesApiClient:
    http = httpx.AsyncClient(
        transport=httpx.MockTransport(handler), base_url="http://api"
    )
    return MoviesApiClient(http)


def test_login_without_invite_raises_no_access() -> None:
    client = _client(lambda _: httpx.Response(403, json={"detail": "No access"}))

    with pytest.raises(NoAccessError):
        asyncio.run(client.login(42, "harry_potter", "Harry"))


def test_search_by_name_encodes_name_as_one_path_segment() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json=[MOVIE])

    movies = asyncio.run(_client(handler).search_by_name("AC/DC?", limit=5))

    assert [m.title for m in movies] == ["Titanic"]
    assert requests[0].url.raw_path == b"/movies/by_name/AC%2FDC%3F?limit=5"


def test_get_watchlist_item_missing_returns_none() -> None:
    client = _client(lambda _: httpx.Response(404, json={"detail": "Not in list"}))

    assert asyncio.run(client.get_watchlist_item(uuid4(), uuid4())) is None


def test_list_watchlist_sends_status_filter() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"items": [], "total": 0})

    page = asyncio.run(
        _client(handler).list_watchlist(uuid4(), WatchStatus.PLANNED, 10, 20)
    )

    assert page.total == 0
    assert dict(seen[0].url.params) == {
        "limit": "10",
        "offset": "20",
        "status": "planned",
    }


def test_set_status_sends_camel_case_body() -> None:
    bodies: list[object] = []
    user_id, movie_id = uuid4(), uuid4()

    def handler(request: httpx.Request) -> httpx.Response:
        bodies.append(json.loads(request.content))
        return httpx.Response(
            200,
            json={
                "movieId": str(movie_id),
                "kind": "movie",
                "title": "Titanic",
                "titleRu": None,
                "releaseYear": 1997,
                "genre": "drama",
                "status": "watching",
                "addedAt": "2026-11-30T00:00:00Z",
                "updatedAt": "2026-11-30T00:00:00Z",
                "myScore": None,
            },
        )

    item = asyncio.run(
        _client(handler).set_status(user_id, movie_id, WatchStatus.WATCHING)
    )

    assert bodies == [{"status": "watching"}]
    assert item.status is WatchStatus.WATCHING


@pytest.mark.parametrize(
    "response",
    [httpx.Response(500, text="boom"), httpx.Response(422, json={"detail": []})],
)
def test_unexpected_status_raises_api_error(response: httpx.Response) -> None:
    client = _client(lambda _: response)

    with pytest.raises(ApiError):
        asyncio.run(client.get_movie(uuid4()))


def test_unreachable_api_raises_api_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    with pytest.raises(ApiError, match="unreachable"):
        asyncio.run(_client(handler).get_movie(uuid4()))
