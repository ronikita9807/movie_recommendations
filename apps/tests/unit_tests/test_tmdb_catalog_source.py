import gzip
import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest

from apps.movies.core.domain.movie import TitleKind
from apps.movies.core.ports.requires.catalog_source import CatalogSourceUnavailableError
from apps.movies.infra.catalog.tmdb_catalog_source import (
    TmdbCatalogSource,
    parse_title,
)

MOVIE: dict[str, Any] = {
    "id": 597,
    "title": "Titanic",
    "original_title": "Titanic",
    "release_date": "1997-11-18",
    "overview": "101-year-old Rose DeWitt Bukater tells the story...",
    "genres": [{"id": 18, "name": "Drama"}, {"id": 10749, "name": "Romance"}],
    "vote_average": 7.9,
    "vote_count": 26000,
    "credits": {
        "cast": [{"name": "Leonardo DiCaprio"}, {"name": "Kate Winslet"}],
        "crew": [
            {"name": "James Cameron", "job": "Director"},
            {"name": "Jon Landau", "job": "Producer"},
        ],
    },
    "translations": {
        "translations": [
            {"iso_639_1": "de", "data": {"title": "Titanic", "overview": "..."}},
            {"iso_639_1": "ru", "data": {"title": "Титаник", "overview": "Сюжет"}},
        ]
    },
    "external_ids": {"imdb_id": "tt0120338"},
}

SERIES: dict[str, Any] = {
    "id": 1396,
    "name": "Breaking Bad",
    "original_name": "Breaking Bad",
    "first_air_date": "2008-01-20",
    "overview": "",
    "genres": [{"id": 18, "name": "Drama"}],
    "created_by": [{"name": "Vince Gilligan"}],
    "number_of_seasons": 5,
    "vote_average": 8.9,
    "vote_count": 15000,
    "credits": {"cast": [{"name": "Bryan Cranston"}]},
    "translations": {
        "translations": [{"iso_639_1": "ru", "data": {"name": "Во все тяжкие"}}]
    },
    "external_ids": {"imdb_id": None},
}


def _source(handler: Callable[[httpx.Request], httpx.Response]) -> TmdbCatalogSource:
    http = httpx.Client(transport=httpx.MockTransport(handler))
    return TmdbCatalogSource(http, api_url="http://api", exports_url="http://files")


def test_parse_movie_takes_director_russian_translation_and_imdb_id() -> None:
    title = parse_title(TitleKind.MOVIE, MOVIE)

    assert title is not None
    assert (title.title, title.release_year, title.tmdb_id) == ("Titanic", 1997, 597)
    assert (title.title_ru, title.overview_ru) == ("Титаник", "Сюжет")
    assert title.directors == ["James Cameron"]
    assert title.genres == ["Drama", "Romance"]
    assert (title.imdb_id, title.rating, title.seasons_count) == (
        "tt0120338",
        7.9,
        None,
    )


def test_parse_series_takes_creators_seasons_and_empty_overview_as_none() -> None:
    title = parse_title(TitleKind.SERIES, SERIES)

    assert title is not None
    assert (title.title, title.title_ru, title.release_year) == (
        "Breaking Bad",
        "Во все тяжкие",
        2008,
    )
    assert (title.directors, title.seasons_count) == (["Vince Gilligan"], 5)
    assert (title.overview, title.overview_ru, title.imdb_id) == (None, None, None)


def test_parse_russian_original_takes_original_name_as_russian_title() -> None:
    russian = {
        **SERIES,
        "name": "Silver Spoon",
        "original_name": "Мажор",
        "original_language": "ru",
        "translations": {"translations": []},
    }

    title = parse_title(TitleKind.SERIES, russian)

    assert title is not None
    assert (title.title, title.title_ru) == ("Silver Spoon", "Мажор")


def test_parse_title_without_release_date_is_skipped() -> None:
    assert parse_title(TitleKind.MOVIE, {**MOVIE, "release_date": ""}) is None


def test_popular_ids_uses_latest_export_and_skips_adult_and_video() -> None:
    lines = [
        {"id": 1, "popularity": 5.0},
        {"id": 2, "popularity": 50.0, "adult": True},
        {"id": 3, "popularity": 30.0},
        {"id": 4, "popularity": 40.0, "video": True},
        {"id": 5, "popularity": 10.0},
    ]
    export = gzip.compress("\n".join(json.dumps(line) for line in lines).encode())
    day_before = datetime.now(UTC).date() - timedelta(days=2)
    expected_name = f"movie_ids_{day_before:%m_%d_%Y}.json.gz"
    requested: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requested.append(request.url.path)
        if request.url.path.endswith(expected_name):
            return httpx.Response(200, content=export)
        return httpx.Response(404)  # yesterday's export is not published yet

    ids = _source(handler).popular_ids(TitleKind.MOVIE, limit=2)

    assert ids == [3, 5]
    assert len(requested) == 2


def test_fetch_titles_skips_deleted_and_retries_rate_limit() -> None:
    calls: dict[str, int] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        calls[path] = calls.get(path, 0) + 1
        assert "credits" in request.url.params["append_to_response"]
        if path == "/movie/597" and calls[path] == 1:
            return httpx.Response(429, headers={"retry-after": "0"})
        if path == "/movie/597":
            return httpx.Response(200, json=MOVIE)
        return httpx.Response(404)

    titles = list(_source(handler).fetch_titles(TitleKind.MOVIE, [597, 404]))

    assert [title.tmdb_id for title in titles] == [597]
    assert calls["/movie/597"] == 2


def test_fetch_titles_server_error_raises() -> None:
    source = _source(lambda _: httpx.Response(500))

    with pytest.raises(CatalogSourceUnavailableError):
        list(source.fetch_titles(TitleKind.SERIES, [1]))


def test_search_takes_movies_and_series_skips_people_and_repeats() -> None:
    results = {
        "Мажор": [
            {"id": 1, "media_type": "tv"},
            {"id": 2, "media_type": "person"},
            {"id": 3, "media_type": "movie"},
            {"id": 4, "media_type": "movie"},
        ],
        "Major": [{"id": 1, "media_type": "tv"}, {"id": 5, "media_type": "tv"}],
    }
    params: list[dict[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/search/multi"
        params.append(dict(request.url.params))
        return httpx.Response(
            200, json={"results": results[request.url.params["query"]]}
        )

    found = _source(handler).search(["Мажор", "Major"], per_query=2)

    assert found == [
        (TitleKind.SERIES, 1),
        (TitleKind.MOVIE, 3),
        (TitleKind.SERIES, 5),
    ]
    assert {p["language"] for p in params} == {"ru-RU"}


def test_search_network_error_is_unavailable() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down", request=request)

    with pytest.raises(CatalogSourceUnavailableError):
        _source(handler).search(["Мажор"], per_query=3)
