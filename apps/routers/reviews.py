from typing import Annotated
from uuid import UUID

from dependency_injector.wiring import Provide, inject
from fastapi import APIRouter, Depends, Path, Query, Response, status

from apps.dependencies import Container
from apps.reviews.core.ports.commands.review import ReviewPublicCommand
from apps.reviews.core.ports.commands.review_delete_command import (
    ReviewDeletePublicCommand,
)
from apps.reviews.core.ports.dto.review import ReviewDTO
from apps.reviews.core.ports.queries.reviews_query_service import ReviewsQueryService
from apps.reviews.core.service.reviews_creation_service import ReviewsCreationService
from apps.routers.api.schemas import ErrorResponse, MessageResponse, ReviewsResponse
from apps.shared.core.exceptions import NotFoundError

router = APIRouter(tags=["reviews"])

_NOT_FOUND = {"model": ErrorResponse, "description": "Отзыв не найден"}


@router.post(
    "/review",
    summary="Создать отзыв",
    description=(
        "Создаёт отзыв пользователя к фильму. Один пользователь может оставить "
        "только один отзыв на фильм. `score` — от 1 до 10."
    ),
    response_model=MessageResponse,
    responses={
        400: {
            "model": ErrorResponse,
            "description": "Отзыв этого пользователя на этот фильм уже существует",
        },
        404: {
            "model": ErrorResponse,
            "description": "Пользователь или фильм не найден",
        },
    },
)
@inject
def create_review(
    command: ReviewPublicCommand,
    reviews_creation_service: ReviewsCreationService = Depends(
        Provide[Container.reviews_creation_service]
    ),
) -> MessageResponse:
    reviews_creation_service.create_review(command)
    return MessageResponse(message="Review created successfully")


@router.patch(
    "/review",
    summary="Обновить отзыв",
    description="Заменяет текст и оценку отзыва `userId` к фильму `movieId`.",
    response_model=MessageResponse,
    responses={404: _NOT_FOUND},
)
@inject
def update_review(
    command: ReviewPublicCommand,
    reviews_creation_service: ReviewsCreationService = Depends(
        Provide[Container.reviews_creation_service]
    ),
) -> MessageResponse:
    reviews_creation_service.update_review(command)
    return MessageResponse(message="Review updated successfully")


@router.delete(
    "/review",
    summary="Удалить один отзыв",
    description="Удаляет отзыв пользователя `userId` к фильму `movieId`.",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    responses={404: _NOT_FOUND},
)
@inject
def delete_review(
    command: ReviewDeletePublicCommand,
    reviews_creation_service: ReviewsCreationService = Depends(
        Provide[Container.reviews_creation_service]
    ),
) -> Response:
    reviews_creation_service.delete_review(command)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/review",
    summary="Получить отзыв пользователя к фильму",
    response_model=ReviewDTO,
    responses={404: _NOT_FOUND},
)
@inject
def get_review(
    user_id: Annotated[UUID, Query(alias="userId")],
    movie_id: Annotated[UUID, Query(alias="movieId")],
    reviews_query_service: ReviewsQueryService = Depends(
        Provide[Container.reviews_query_service]
    ),
) -> ReviewDTO:
    review = reviews_query_service.get(user_id, movie_id)
    if review is None:
        raise NotFoundError("Review not found")
    return review


@router.get(
    "/reviews/by_user_name/{name}",
    summary="Получить отзывы пользователя по имени",
    description="Возвращает отзывы пользователя с точным совпадением `userName`.",
    response_model=ReviewsResponse,
)
@inject
def get_reviews(
    name: str = Path(..., title="User name", examples=["harry"]),
    reviews_query_service: ReviewsQueryService = Depends(
        Provide[Container.reviews_query_service]
    ),
) -> ReviewsResponse:
    return ReviewsResponse(reviews=reviews_query_service.find_by_user_name(name))


@router.delete(
    "/reviews",
    summary="Удалить все отзывы",
    description=(
        "Полностью очищает коллекцию отзывов. **Осторожно: разрушительная операция.**"
    ),
    response_model=MessageResponse,
)
@inject
def delete_reviews_all(
    reviews_creation_service: ReviewsCreationService = Depends(
        Provide[Container.reviews_creation_service]
    ),
) -> MessageResponse:
    reviews_creation_service.delete_reviews()
    return MessageResponse(message="Reviews deleted successfully")
