"""CatalogSource backed by TMDB (https://developer.themoviedb.org).

Popular ids come from TMDB's daily id export (one gzipped JSON object per line
with a popularity score), details from the API, one request per title with
credits, translations and external ids appended.
"""

import gzip
import heapq
import json
import logging
import time
from collections.abc import Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from typing import Any

import httpx

from apps.movies.core.domain.movie import TitleKind
from apps.movies.core.ports.dto.catalog_title import CatalogTitle
from apps.movies.core.ports.requires.catalog_source import CatalogSource

logger = logging.getLogger(__name__)

API_URL = "https://api.themoviedb.org/3"
EXPORTS_URL = "https://files.tmdb.org/p/exports"
# TMDB allows roughly 40-50 requests per second; 8 parallel requests with the
# usual latency stay around that, and 429 responses are retried anyway.
WORKERS = 8
MAX_RETRIES = 5

_API_PATH = {TitleKind.MOVIE: "movie", TitleKind.SERIES: "tv"}
_EXPORT_NAME = {TitleKind.MOVIE: "movie_ids", TitleKind.SERIES: "tv_series_ids"}


class TmdbCatalogSource(CatalogSource):
    def __init__(
        self, http: httpx.Client, api_url: str = API_URL, exports_url: str = EXPORTS_URL
    ) -> None:
        # `http` carries the "Authorization: Bearer <read access token>" header.
        self._http = http
        self._api_url = api_url
        self._exports_url = exports_url

    def popular_ids(self, kind: TitleKind, limit: int) -> list[int]:
        export = self._download_export(kind)
        candidates = (
            entry
            for entry in map(json.loads, gzip.decompress(export).splitlines())
            # Adult titles and "video" entries (direct-to-video extras) are out.
            if not entry.get("adult") and not entry.get("video")
        )
        top = heapq.nlargest(limit, candidates, key=lambda e: e.get("popularity", 0))
        return [entry["id"] for entry in top]

    def fetch_titles(
        self, kind: TitleKind, tmdb_ids: Sequence[int]
    ) -> Iterator[CatalogTitle]:
        with ThreadPoolExecutor(max_workers=WORKERS) as pool:
            for title in pool.map(lambda tmdb_id: self._fetch(kind, tmdb_id), tmdb_ids):
                if title is not None:
                    yield title

    def _download_export(self, kind: TitleKind) -> bytes:
        # The export for a day appears in the morning (UTC) of the next one.
        today = datetime.now(UTC).date()
        for day in (today - timedelta(days=1), today - timedelta(days=2)):
            url = (
                f"{self._exports_url}/{_EXPORT_NAME[kind]}_{_export_date(day)}.json.gz"
            )
            response = self._http.get(url, timeout=120)
            if response.status_code == httpx.codes.NOT_FOUND:
                continue
            response.raise_for_status()
            return response.content
        raise RuntimeError(f"No TMDB {kind} id export for the last two days")

    def _fetch(self, kind: TitleKind, tmdb_id: int) -> CatalogTitle | None:
        url = f"{self._api_url}/{_API_PATH[kind]}/{tmdb_id}"
        params = {
            "language": "en-US",
            "append_to_response": "credits,translations,external_ids",
        }
        for attempt in range(MAX_RETRIES):
            response = self._http.get(url, params=params)
            if response.status_code == httpx.codes.TOO_MANY_REQUESTS:
                time.sleep(float(response.headers.get("retry-after", 2**attempt)))
                continue
            if response.status_code == httpx.codes.NOT_FOUND:
                return None  # deleted since the export was made
            response.raise_for_status()
            return parse_title(kind, response.json())
        raise RuntimeError(f"TMDB rate limit: gave up on {kind} {tmdb_id}")


def _export_date(day: date) -> str:
    return day.strftime("%m_%d_%Y")


def _russian(details: dict[str, Any]) -> dict[str, Any]:
    for translation in details.get("translations", {}).get("translations", []):
        if translation.get("iso_639_1") == "ru":
            data: dict[str, Any] = translation.get("data") or {}
            return data
    return {}


def _year(raw_date: str | None) -> int | None:
    return int(raw_date[:4]) if raw_date else None


# Any: TMDB JSON, read field by field with defaults for missing values.
def parse_title(kind: TitleKind, details: dict[str, Any]) -> CatalogTitle | None:
    """A CatalogTitle from TMDB details; None for titles without a release date."""
    is_movie = kind is TitleKind.MOVIE
    year = _year(details.get("release_date" if is_movie else "first_air_date"))
    if year is None:
        return None
    ru = _russian(details)
    credits = details.get("credits", {})
    if is_movie:
        directors = [
            person["name"]
            for person in credits.get("crew", [])
            if person.get("job") == "Director"
        ]
    else:
        directors = [person["name"] for person in details.get("created_by", [])]
    title = details["title" if is_movie else "name"]
    return CatalogTitle(
        kind=kind,
        tmdb_id=details["id"],
        title=title,
        original_title=details.get(
            "original_title" if is_movie else "original_name", title
        ),
        release_year=year,
        overview=details.get("overview") or None,
        title_ru=(ru.get("title" if is_movie else "name") or None),
        overview_ru=ru.get("overview") or None,
        genres=[genre["name"] for genre in details.get("genres", [])],
        directors=directors,
        cast=[person["name"] for person in credits.get("cast", [])],
        imdb_id=details.get("external_ids", {}).get("imdb_id") or None,
        rating=details.get("vote_average"),
        votes=details.get("vote_count"),
        seasons_count=None if is_movie else details.get("number_of_seasons"),
    )


def create_tmdb_catalog_source(token: str | None) -> TmdbCatalogSource:
    if not token:
        raise RuntimeError("TMDB_API_TOKEN is not set")
    http = httpx.Client(
        headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
        timeout=30,
    )
    return TmdbCatalogSource(http)
