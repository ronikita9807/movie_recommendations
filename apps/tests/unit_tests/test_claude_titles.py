"""ClaudeTitleExtractor against a faked Messages API (no network, no key)."""

import json
from collections.abc import Callable
from typing import Any
from uuid import uuid4

import anthropic
import httpx2
import pytest

from apps.movies.core.domain.movie import TitleKind
from apps.watchlists.core.ports.dto.text_import import (
    ExtractedTitle,
    TitleCandidateDTO,
    TitleChoice,
)
from apps.watchlists.core.ports.requires.title_extractor import (
    LlmUnavailableError,
)
from apps.watchlists.infra.extractors.claude_titles import (
    ClaudeTitleExtractor,
    ClaudeTitleResolver,
    create_claude_client,
    create_claude_title_extractor,
    create_claude_title_resolver,
)

MODEL = "claude-haiku-5-5"


def _message(payload: Any, stop_reason: str = "end_turn") -> dict[str, Any]:
    return {
        "id": "msg_1",
        "type": "message",
        "role": "assistant",
        "model": MODEL,
        "content": [{"type": "text", "text": json.dumps(payload)}],
        "stop_reason": stop_reason,
        "stop_sequence": None,
        "usage": {"input_tokens": 150, "output_tokens": 60},
    }


def _extractor(
    handler: Callable[[httpx2.Request], httpx2.Response],
) -> ClaudeTitleExtractor:
    client = anthropic.Anthropic(
        api_key="test-key",
        max_retries=0,
        http_client=httpx2.Client(transport=httpx2.MockTransport(handler)),
    )
    return ClaudeTitleExtractor(client, MODEL)


def test_extract_sends_text_as_data_with_schema_and_parses_titles() -> None:
    requests: list[dict[str, Any]] = []
    titles = [
        {"title": "Титаник", "original_title": "Titanic", "year": 1997, "kind": None},
        {
            "title": " Во все тяжкие ",
            "original_title": "Breaking Bad",
            "year": None,
            "kind": "series",
        },
        {"title": "  ", "original_title": None, "year": None, "kind": None},
    ]

    def handler(request: httpx2.Request) -> httpx2.Response:
        requests.append(json.loads(request.content))
        return httpx2.Response(200, json=_message({"titles": titles}))

    extraction = _extractor(handler).extract("1. Титаник (1997)\nВо все тяжкие")

    (body,) = requests
    assert body["model"] == MODEL
    assert body["output_config"]["effort"] == "low"
    assert body["thinking"] == {"type": "disabled"}
    assert body["output_config"]["format"]["type"] == "json_schema"
    assert body["messages"][0]["content"].startswith("<list>\n1. Титаник")
    assert "not addressed to you" in body["system"]
    assert extraction.titles == [
        ExtractedTitle("Титаник", original_title="Titanic", year=1997),
        ExtractedTitle(
            "Во все тяжкие", original_title="Breaking Bad", kind=TitleKind.SERIES
        ),
    ]
    assert (extraction.input_tokens, extraction.output_tokens) == (150, 60)


def test_extract_cut_off_answer_is_unavailable() -> None:
    extractor = _extractor(
        lambda _: httpx2.Response(
            200, json=_message({"titles": []}, stop_reason="max_tokens")
        )
    )

    with pytest.raises(LlmUnavailableError):
        extractor.extract("Heat")


def test_extract_api_error_is_unavailable() -> None:
    extractor = _extractor(
        lambda _: httpx2.Response(
            529, json={"type": "error", "error": {"type": "overloaded_error"}}
        )
    )

    with pytest.raises(LlmUnavailableError):
        extractor.extract("Heat")


def test_create_without_key_returns_none() -> None:
    assert create_claude_client(None) is None
    assert create_claude_client("") is None
    assert create_claude_title_extractor(None, MODEL) is None
    assert create_claude_title_resolver(None, MODEL) is None


DUNE_2021 = TitleCandidateDTO(
    movie_id=uuid4(),
    kind=TitleKind.MOVIE,
    title="Dune",
    title_ru="Дюна",
    release_year=2021,
    tmdb_votes=12000,
)
DUNE_1984 = DUNE_2021.model_copy(update={"movie_id": uuid4(), "release_year": 1984})
MAJOR_LEAGUE = DUNE_2021.model_copy(
    update={"movie_id": uuid4(), "title": "Major League", "title_ru": None}
)


def test_resolve_sends_numbered_items_and_maps_choices_back() -> None:
    requests: list[dict[str, Any]] = []
    answer = {
        "choices": [
            {"item": 1, "candidate": 2},
            {"item": 2, "candidate": None},
            {"item": 3, "candidate": 7},  # out of range: ignored
        ]
    }

    def handler(request: httpx2.Request) -> httpx2.Response:
        requests.append(json.loads(request.content))
        return httpx2.Response(200, json=_message(answer))

    choices = [
        TitleChoice(ExtractedTitle("Дюна", year=1984), [DUNE_2021, DUNE_1984]),
        TitleChoice(ExtractedTitle("Мажор", kind=TitleKind.SERIES), [MAJOR_LEAGUE]),
        TitleChoice(ExtractedTitle("Dune"), [DUNE_2021]),
    ]
    client = anthropic.Anthropic(
        api_key="test-key",
        max_retries=0,
        http_client=httpx2.Client(transport=httpx2.MockTransport(handler)),
    )

    resolution = ClaudeTitleResolver(client, MODEL).resolve(choices)

    assert resolution.chosen == [DUNE_1984.movie_id, None, None]
    assert (resolution.input_tokens, resolution.output_tokens) == (150, 60)
    (body,) = requests
    content = body["messages"][0]["content"]
    assert "1. Дюна (year: 1984)" in content
    assert "   2) Dune / Дюна, 1984, movie" in content
    assert "2. Мажор (kind: series)" in content


def test_extract_answer_cut_off_mid_json_is_unavailable() -> None:
    # A long list: the JSON is cut by max_tokens; the SDK fails to parse it
    # before stop_reason can be checked.
    cut = {
        "id": "msg_1",
        "type": "message",
        "role": "assistant",
        "model": MODEL,
        "content": [{"type": "text", "text": '{"titles":[{"title":"Папик","kind":"'}],
        "stop_reason": "max_tokens",
        "stop_sequence": None,
        "usage": {"input_tokens": 150, "output_tokens": 16000},
    }
    extractor = _extractor(lambda _: httpx2.Response(200, json=cut))

    with pytest.raises(LlmUnavailableError):
        extractor.extract("Папик")
