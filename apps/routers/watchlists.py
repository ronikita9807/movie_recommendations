from typing import Annotated
from uuid import UUID

from dependency_injector.wiring import Provide, inject
from fastapi import APIRouter, Depends, Path, Query, Response, status

from apps.dependencies import Container
from apps.routers.api.schemas import ErrorResponse
from apps.shared.core.exceptions import NotFoundError
from apps.watchlists.core.domain.watchlist_entry import WatchStatus
from apps.watchlists.core.ports.commands.watchlist import (
    RatingPublicCommand,
    WatchlistBulkAddPublicCommand,
    WatchlistImportPublicCommand,
    WatchlistStatusPublicCommand,
)
from apps.watchlists.core.ports.dto.text_import import (
    WatchlistBulkAddedDTO,
    WatchlistImportResultDTO,
)
from apps.watchlists.core.ports.dto.watchlist import WatchlistItemDTO, WatchlistPageDTO
from apps.watchlists.core.ports.queries.watchlist_query_service import (
    WatchlistQueryService,
)
from apps.watchlists.core.service.watchlist_import_service import (
    WatchlistImportService,
)
from apps.watchlists.core.service.watchlist_service import WatchlistService

router = APIRouter(tags=["watchlists"])

UserId = Annotated[UUID, Path(description="`userId` пользователя")]
MovieId = Annotated[UUID, Path(description="`movieId` фильма")]
_NOT_IN_LIST = {"model": ErrorResponse, "description": "Фильма нет в списке"}
_NO_USER_OR_MOVIE = {
    "model": ErrorResponse,
    "description": "Пользователь или фильм не найден",
}


def _item_or_404(
    query_service: WatchlistQueryService, user_id: UUID, movie_id: UUID
) -> WatchlistItemDTO:
    item = query_service.get_item(user_id, movie_id)
    if item is None:
        raise NotFoundError("Movie is not in the watchlist")
    return item


@router.get(
    "/users/{user_id}/watchlist",
    summary="Список фильмов пользователя",
    description=(
        "Сначала «смотрю», затем «хочу посмотреть», затем «посмотрел»; внутри — "
        "по дате последнего изменения. `myScore` — оценка пользователя, если есть. "
        "`total` — сколько всего записей под фильтром (для листания)."
    ),
    response_model=WatchlistPageDTO,
)
@inject
def list_watchlist(
    user_id: UserId,
    status_filter: Annotated[
        WatchStatus | None, Query(alias="status", description="Фильтр по статусу")
    ] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 10,
    offset: Annotated[int, Query(ge=0)] = 0,
    query_service: WatchlistQueryService = Depends(
        Provide[Container.watchlist_query_service]
    ),
) -> WatchlistPageDTO:
    return query_service.list_items(user_id, status_filter, limit, offset)


@router.get(
    "/users/{user_id}/watchlist/{movie_id}",
    summary="Фильм в списке пользователя",
    response_model=WatchlistItemDTO,
    responses={404: _NOT_IN_LIST},
)
@inject
def get_watchlist_item(
    user_id: UserId,
    movie_id: MovieId,
    query_service: WatchlistQueryService = Depends(
        Provide[Container.watchlist_query_service]
    ),
) -> WatchlistItemDTO:
    return _item_or_404(query_service, user_id, movie_id)


@router.put(
    "/users/{user_id}/watchlist/{movie_id}",
    summary="Добавить фильм в список или сменить статус",
    description="`status`: `planned` — хочу посмотреть, `watching` — смотрю, "
    "`watched` — посмотрел. Повторный вызов просто меняет статус.",
    response_model=WatchlistItemDTO,
    responses={404: _NO_USER_OR_MOVIE},
)
@inject
def put_watchlist_item(
    user_id: UserId,
    movie_id: MovieId,
    command: WatchlistStatusPublicCommand,
    service: WatchlistService = Depends(Provide[Container.watchlist_service]),
    query_service: WatchlistQueryService = Depends(
        Provide[Container.watchlist_query_service]
    ),
) -> WatchlistItemDTO:
    service.set_status(user_id, movie_id, command.status)
    return _item_or_404(query_service, user_id, movie_id)


@router.delete(
    "/users/{user_id}/watchlist/{movie_id}",
    summary="Убрать фильм из списка",
    description="Оценка пользователя к фильму при этом сохраняется.",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    responses={404: _NOT_IN_LIST},
)
@inject
def delete_watchlist_item(
    user_id: UserId,
    movie_id: MovieId,
    service: WatchlistService = Depends(Provide[Container.watchlist_service]),
) -> Response:
    service.remove(user_id, movie_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put(
    "/users/{user_id}/ratings/{movie_id}",
    summary="Оценить фильм",
    description=(
        "Ставит или меняет оценку 1–10 (отзыв пользователя к фильму) и отмечает "
        "фильм в списке как «посмотрел». `text` необязателен; если не передан, "
        "текст существующего отзыва не меняется."
    ),
    response_model=WatchlistItemDTO,
    responses={404: _NO_USER_OR_MOVIE},
)
@inject
def rate_movie(
    user_id: UserId,
    movie_id: MovieId,
    command: RatingPublicCommand,
    service: WatchlistService = Depends(Provide[Container.watchlist_service]),
    query_service: WatchlistQueryService = Depends(
        Provide[Container.watchlist_query_service]
    ),
) -> WatchlistItemDTO:
    service.rate(user_id, movie_id, command)
    return _item_or_404(query_service, user_id, movie_id)


@router.post(
    "/users/{user_id}/watchlist/import",
    summary="Добавить в список фильмы из текста",
    description=(
        "Находит в тексте названия (по одному на строку, с нумерацией, оценками, "
        "комментариями — неважно), сопоставляет их с каталогом и **сразу "
        "добавляет** найденные со статусом `status`. Уже бывшие в списке не "
        "меняются (`alreadyInList`); лишнее пользователь убирает потом "
        "(`DELETE /users/{userId}/watchlist/{movieId}`).\n\n"
        "Не больше двух запросов к Claude на импорт: разбор текста и выбор среди "
        "нескольких подходящих тайтлов (одним запросом для всех). Тайтлы, которых "
        "нет в каталоге, ищутся в TMDB. Claude — не больше `LLM_IMPORTS_PER_DAY` "
        "импортов за 24 часа на пользователя; без ключа, при ошибке или сверх "
        "лимита — разбор по строкам и самый популярный из точных совпадений "
        "(`extractor`: `claude` / `lines`, `llmLimitReached`)."
    ),
    response_model=WatchlistImportResultDTO,
    responses={404: {"model": ErrorResponse, "description": "Пользователь не найден"}},
)
@inject
def import_watchlist_text(
    user_id: UserId,
    command: WatchlistImportPublicCommand,
    service: WatchlistImportService = Depends(
        Provide[Container.watchlist_import_service]
    ),
) -> WatchlistImportResultDTO:
    return service.import_list(user_id, command.text, command.status)


@router.post(
    "/users/{user_id}/watchlist/bulk",
    summary="Добавить несколько фильмов в список",
    description=(
        "Одной транзакцией: либо добавляются все, либо ни один. Фильмы, которые "
        "уже есть в списке, сохраняют свой статус и считаются в `skipped`."
    ),
    response_model=WatchlistBulkAddedDTO,
    responses={404: _NO_USER_OR_MOVIE},
)
@inject
def bulk_add_to_watchlist(
    user_id: UserId,
    command: WatchlistBulkAddPublicCommand,
    service: WatchlistService = Depends(Provide[Container.watchlist_service]),
) -> WatchlistBulkAddedDTO:
    return service.add_many(user_id, command.movie_ids, command.status)
