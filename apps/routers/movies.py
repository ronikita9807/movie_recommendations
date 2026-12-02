from typing import Annotated
from uuid import UUID

from dependency_injector.wiring import Provide, inject
from fastapi import APIRouter, Depends, Path, Query, status

from apps.dependencies import Container
from apps.movies.core.ports.dto.movie import MovieDTO
from apps.movies.core.ports.dto.vectorization import VectorizationStatusDTO
from apps.movies.core.ports.queries.movies_query_service import MoviesQueryService
from apps.movies.core.service.movies_save_service import MoviesSaveService
from apps.movies.core.service.search_movie_by_description_service import (
    SearchMovieByDescriptionService,
)
from apps.movies.core.service.search_movie_by_name_service import (
    SearchMovieByNameService,
)
from apps.movies.core.service.vectorization_job import VectorizationJob
from apps.routers.api.schemas import ErrorResponse, MessageResponse
from apps.shared.core.exceptions import NotFoundError

router = APIRouter(tags=["movies"])


@router.post(
    "/update-movies",
    summary="Загрузить каталог фильмов",
    description=(
        "Загружает фильмы из CSV-датасета в БД. Выполняется один раз: если каталог "
        "уже загружен, вернётся 409 (у фильмов в датасете нет естественного "
        "уникального ключа, поэтому повторная загрузка создала бы дубли). "
        "Для перезагрузки сначала вызовите `DELETE /movies`."
    ),
    response_model=MessageResponse,
    responses={
        409: {"model": ErrorResponse, "description": "Каталог уже загружен"},
    },
)
@inject
def update_movies(
    movies_save_service: MoviesSaveService = Depends(
        Provide[Container.movies_save_service]
    ),
) -> MessageResponse:
    movies_save_service.update_movies()
    return MessageResponse(message="Movies saved successfully")


_RUNNING_CONFLICT = {
    "model": ErrorResponse,
    "description": "Идёт векторизация, дождитесь её окончания",
}


@router.post(
    "/update-movies-vectors",
    summary="Запустить векторизацию фильмов в фоне",
    description=(
        "Запускает в фоне расчёт эмбеддингов для фильмов, у которых их ещё нет, "
        "и сразу возвращает статус (202). Ход работы — "
        "`GET /movies-vectors/status`. Если векторизация уже идёт, новая не "
        "запускается, возвращается текущий статус. Уже посчитанные вектора "
        "пропускаются, прерванный запуск продолжается с места остановки. "
        "Весь каталог — ~1–1.5 ч на CPU."
    ),
    status_code=status.HTTP_202_ACCEPTED,
    response_model=VectorizationStatusDTO,
)
@inject
def update_movies_vectors(
    vectorization_job: VectorizationJob = Depends(Provide[Container.vectorization_job]),
) -> VectorizationStatusDTO:
    return vectorization_job.start()


@router.get(
    "/movies-vectors/status",
    summary="Статус векторизации фильмов",
    description=(
        "Состояние фоновой векторизации в этом процессе (`idle` — не "
        "запускалась с момента старта сервиса) и прогресс из БД: сколько "
        "фильмов уже имеют вектор."
    ),
    response_model=VectorizationStatusDTO,
)
@inject
def get_vectorization_status(
    vectorization_job: VectorizationJob = Depends(Provide[Container.vectorization_job]),
) -> VectorizationStatusDTO:
    return vectorization_job.status()


@router.delete(
    "/movies",
    summary="Удалить все фильмы",
    description=(
        "Полностью очищает каталог фильмов. **Осторожно:** вместе с фильмами "
        "каскадно удаляются все отзывы на них."
    ),
    response_model=MessageResponse,
    responses={409: _RUNNING_CONFLICT},
)
@inject
def delete_movies(
    movies_save_service: MoviesSaveService = Depends(
        Provide[Container.movies_save_service]
    ),
    vectorization_job: VectorizationJob = Depends(Provide[Container.vectorization_job]),
) -> MessageResponse:
    vectorization_job.run_while_idle(movies_save_service.delete_movies)
    return MessageResponse(message="Movies deleted successfully")


@router.delete(
    "/movies-vectors",
    summary="Удалить все векторные представления",
    description="Очищает таблицу эмбеддингов, не затрагивая сами фильмы.",
    response_model=MessageResponse,
    responses={409: _RUNNING_CONFLICT},
)
@inject
def delete_movie_vectors(
    movies_save_service: MoviesSaveService = Depends(
        Provide[Container.movies_save_service]
    ),
    vectorization_job: VectorizationJob = Depends(Provide[Container.vectorization_job]),
) -> MessageResponse:
    vectorization_job.run_while_idle(movies_save_service.delete_movies_vectors)
    return MessageResponse(message="Movies vectors deleted successfully")


@router.get(
    "/movies/by_name/{name}",
    summary="Поиск фильмов по названию",
    description=(
        "Ищет фильмы и сериалы по подстроке `name` в оригинальном или русском "
        "названии без учёта регистра (`%` и `_` ищутся как обычные символы). "
        "Сначала точное совпадение, затем названия, начинающиеся с `name`, "
        "остальные — сначала популярные.\n\n"
        "Если точного совпадения нет, название ищется в TMDB (не чаще раза в сутки "
        "на запрос), найденные тайтлы **добавляются в каталог** и попадают в ответ; "
        "векторы для поиска по описанию считаются в фоне. Без `TMDB_API_TOKEN` или "
        "при недоступности TMDB — только наш каталог.\n\n"
        "Пример запроса: `/movies/by_name/Harry Potter`."
    ),
    response_model=list[MovieDTO],
)
@inject
def find_by_name(
    name: str = Path(
        ...,
        title="Film name",
        description="Часть или полное название фильма",
        examples=["Harry Potter"],
    ),
    limit: int = Query(50, ge=1, le=200, description="Сколько фильмов вернуть"),
    service: SearchMovieByNameService = Depends(
        Provide[Container.search_movie_by_name_service]
    ),
) -> list[MovieDTO]:
    return service.find(name=name, limit=limit)


_DESCRIPTION_SEARCH_DOC = (
    "Ищет фильмы, ближайшие по смыслу к описанию сюжета — на русском или "
    "английском (эмбеддинги EmbeddingGemma, cosine distance). Результаты "
    "отсортированы по релевантности. Требует предварительного "
    "`POST /update-movies-vectors`."
)


@router.get(
    "/movies/search",
    summary="Семантический поиск по описанию",
    description=_DESCRIPTION_SEARCH_DOC,
    response_model=list[MovieDTO],
)
@inject
def search_movies(
    q: Annotated[
        str,
        Query(
            min_length=1,
            max_length=1000,
            description="Описание сюжета или сцены своими словами",
            examples=[
                "корабль врезается в айсберг, а двое влюблённых пытаются спастись"
            ],
        ),
    ],
    limit: Annotated[
        int, Query(ge=1, le=50, description="Сколько фильмов вернуть")
    ] = 10,
    search_movie_by_description_service: SearchMovieByDescriptionService = Depends(
        Provide[Container.search_movie_by_description_service]
    ),
) -> list[MovieDTO]:
    return search_movie_by_description_service.find_movies_by_description(
        description=q, limit=limit
    )


@inject
def _find_by_description(
    description: str = Path(
        ...,
        title="Film description",
        description="Короткое описание сюжета/сцены",
        examples=["Jack trying to save Rose from a sinking ship"],
    ),
    search_movie_by_description_service: SearchMovieByDescriptionService = Depends(
        Provide[Container.search_movie_by_description_service]
    ),
) -> list[MovieDTO]:
    return search_movie_by_description_service.find_movies_by_description(
        description=description
    )


# Old paths: the description in the path breaks on "/" and "?" and has no room
# for options. Kept for backward compatibility; use GET /movies/search?q=.
_DEPRECATED_DOC = (
    "Устаревший путь: текст в пути ломается на `/` и `?`. "
    "Используйте `GET /movies/search?q=...`. Возвращает 10 фильмов."
)
for _path in (
    "/movies/by_description/{description}",
    "/movies/by_desription/{description}",  # with the original typo
):
    router.add_api_route(
        _path,
        _find_by_description,
        methods=["GET"],
        summary="Семантический поиск по описанию (устаревший путь)",
        description=_DEPRECATED_DOC,
        response_model=list[MovieDTO],
        deprecated=True,
    )


# Registered last: /movies/search and /movies/by_name/... are matched first.
@router.get(
    "/movies/{movie_id}",
    summary="Фильм по id",
    response_model=MovieDTO,
    responses={404: {"model": ErrorResponse, "description": "Фильм не найден"}},
)
@inject
def get_movie(
    movie_id: Annotated[UUID, Path(description="`movieId` фильма")],
    movies_query_service: MoviesQueryService = Depends(
        Provide[Container.movies_query_service]
    ),
) -> MovieDTO:
    movies = movies_query_service.get_movies_by_ids([movie_id])
    if not movies:
        raise NotFoundError("Movie not found")
    return movies[0]
