from dependency_injector.wiring import Provide, inject
from fastapi import APIRouter, Depends

from apps.dependencies import Container
from apps.routers.api.schemas import (
    ErrorResponse,
    MessageResponse,
    UserCreatedResponse,
)
from apps.users.core.ports.comands.user import UserPublicCommand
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
