from typing import Annotated
from uuid import UUID

from dependency_injector.wiring import Provide, inject
from fastapi import APIRouter, Depends, Path, Query

from apps.dependencies import Container
from apps.routers.api.schemas import (
    ErrorResponse,
    MessageResponse,
    UserCreatedResponse,
)
from apps.shared.core.exceptions import NotFoundError
from apps.users.core.ports.commands.user import UserPublicCommand
from apps.users.core.ports.dto.user import UserDTO
from apps.users.core.ports.queries.users_query_service import UsersQueryService
from apps.users.core.service.users_creation_service import UsersCreationService

router = APIRouter(tags=["users"])


@router.post(
    "/user",
    summary="Создать пользователя",
    description=(
        "Создаёт нового пользователя. `userName` уникален. "
        "В ответе возвращается `userId` — он нужен для создания отзывов."
    ),
    response_model=UserCreatedResponse,
    responses={
        400: {
            "model": ErrorResponse,
            "description": "Пользователь с таким `userName` уже существует",
        },
    },
)
@inject
def create_user(
    command: UserPublicCommand,
    users_creation_service: UsersCreationService = Depends(
        Provide[Container.users_creation_service]
    ),
) -> UserCreatedResponse:
    user_id = users_creation_service.create_user(command)
    return UserCreatedResponse(message="User created successfully", user_id=user_id)


@router.delete(
    "/users",
    summary="Удалить всех пользователей",
    description=(
        "Полностью очищает список пользователей вместе с их отзывами. "
        "**Осторожно: операция необратима.**"
    ),
    response_model=MessageResponse,
)
@inject
def delete_users(
    users_creation_service: UsersCreationService = Depends(
        Provide[Container.users_creation_service]
    ),
) -> MessageResponse:
    users_creation_service.delete_users()
    return MessageResponse(message="Users deleted successfully")


@router.get(
    "/users/{user_id}",
    summary="Получить пользователя по id",
    response_model=UserDTO,
    responses={404: {"model": ErrorResponse, "description": "Пользователь не найден"}},
)
@inject
def get_user(
    user_id: Annotated[UUID, Path(description="`userId` пользователя")],
    users_query_service: UsersQueryService = Depends(
        Provide[Container.users_query_service]
    ),
) -> UserDTO:
    user = users_query_service.get_by_id(user_id)
    if user is None:
        raise NotFoundError("User not found")
    return user


@router.get(
    "/users",
    summary="Найти пользователей по имени",
    description="Ищет пользователей по подстроке в `userName` без учёта регистра.",
    response_model=list[UserDTO],
)
@inject
def find_users(
    name: Annotated[
        str,
        Query(min_length=1, max_length=100, description="Часть `userName`"),
    ],
    users_query_service: UsersQueryService = Depends(
        Provide[Container.users_query_service]
    ),
) -> list[UserDTO]:
    return users_query_service.find_by_name(name)
