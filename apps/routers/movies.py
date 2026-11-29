from dependency_injector.wiring import Provide, inject
from fastapi import APIRouter, Depends, Path, Query

from apps.dependencies import Container
from apps.movies.core.ports.dto.movie import MovieDTO
from apps.movies.core.ports.queries.movies_query_service import MoviesQueryService
from apps.movies.core.service.movie_vectors_generation_service import (
    MovieVectorsGenerationService,
)
from apps.movies.core.service.movies_save_service import MoviesSaveService
from apps.movies.core.service.search_movie_by_description_service import (
    SearchMovieByDescriptionService,
)
from apps.routers.api.schemas import ErrorResponse, MessageResponse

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


@router.post(
    "/update-movies-vectors",
    summary="Сгенерировать векторные представления фильмов",
    description=(
        "Строит эмбеддинги для фильмов, у которых их ещё нет. Повторный запуск "
        "безопасен: уже посчитанные вектора пропускаются, прерванный запуск "
        "продолжается с места остановки. Полный прогон занимает ~30 минут."
    ),
    response_model=MessageResponse,
)
@inject
def update_movies_vectors(
    movie_vectors_generation_service: MovieVectorsGenerationService = Depends(
        Provide[Container.movie_vectors_generation_service]
    ),
) -> MessageResponse:
    movie_vectors_generation_service.create_vectorized_representation()
    return MessageResponse(message="Movies vectors saved successfully")


@router.delete(
    "/movies",
    summary="Удалить все фильмы",
    description=(
        "Полностью очищает каталог фильмов. **Осторожно:** вместе с фильмами "
        "каскадно удаляются все отзывы на них."
    ),
    response_model=MessageResponse,
)
@inject
def delete_movies(
    movies_save_service: MoviesSaveService = Depends(
        Provide[Container.movies_save_service]
    ),
) -> MessageResponse:
    movies_save_service.delete_movies()
    return MessageResponse(message="Movies deleted successfully")


@router.delete(
    "/movies-vectors",
    summary="Удалить все векторные представления",
    description="Очищает таблицу эмбеддингов, не затрагивая сами фильмы.",
    response_model=MessageResponse,
)
@inject
def delete_movie_vectors(
    movie_vectors_generation_service: MovieVectorsGenerationService = Depends(
        Provide[Container.movie_vectors_generation_service]
    ),
) -> MessageResponse:
    movie_vectors_generation_service.delete_movies_vectors()
    return MessageResponse(message="Movies vectors deleted successfully")


@router.get(
    "/movies/by_name/{name}",
    summary="Поиск фильмов по названию",
    description=(
        "Ищет фильмы по подстроке `name` в названии без учёта регистра "
        "(`%` и `_` ищутся как обычные символы). Сначала точное совпадение, "
        "затем названия, начинающиеся с `name`, остальные — по алфавиту. "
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
    movies_query_service: MoviesQueryService = Depends(
        Provide[Container.movies_query_service]
    ),
) -> list[MovieDTO]:
    return movies_query_service.find_by_name(name=name, limit=limit)


@inject
def _find_by_description(
    description: str = Path(
        ...,
        title="Film description",
        description="Короткое описание сюжета/сцены (на английском)",
        examples=["Jack trying to save Rose from a sinking ship"],
    ),
    search_movie_by_description_service: SearchMovieByDescriptionService = Depends(
        Provide[Container.search_movie_by_description_service]
    ),
) -> list[MovieDTO]:
    return search_movie_by_description_service.find_movies_by_description(
        description=description
    )


_DESCRIPTION_SEARCH_DOC = (
    "Ищет 10 фильмов, ближайших по смыслу к тексту `description` "
    "(cosine distance между Word2Vec-эмбеддингами). "
    "Результаты отсортированы по релевантности. "
    "Требует предварительного `POST /update-movies-vectors`."
)

router.add_api_route(
    "/movies/by_description/{description}",
    _find_by_description,
    methods=["GET"],
    summary="Семантический поиск по описанию",
    description=_DESCRIPTION_SEARCH_DOC,
    response_model=list[MovieDTO],
)
# Old path with a typo, kept for backward compatibility.
router.add_api_route(
    "/movies/by_desription/{description}",
    _find_by_description,
    methods=["GET"],
    summary="Семантический поиск по описанию (устаревший путь)",
    description=(
        "Устаревший путь с опечаткой, используйте "
        "`/movies/by_description/{description}`."
    ),
    response_model=list[MovieDTO],
    deprecated=True,
)
