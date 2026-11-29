from typing import Annotated
from uuid import UUID

from dependency_injector.wiring import Provide, inject
from fastapi import APIRouter, Depends, Path, Response, status

from apps.dependencies import Container
from apps.routers.api.schemas import ErrorResponse, TelegramInviteCreatedResponse
from apps.users.core.ports.commands.telegram_account import (
    TelegramInvitePublicCommand,
    TelegramLoginPublicCommand,
)
from apps.users.core.ports.dto.telegram_account import (
    TelegramAccountDTO,
    TelegramLoginDTO,
)
from apps.users.core.ports.queries.telegram_accounts_query_service import (
    TelegramAccountsQueryService,
)
from apps.users.core.service.telegram_accounts_service import TelegramAccountsService

router = APIRouter(tags=["telegram"])


@router.post(
    "/telegram-accounts",
    summary="Выдать доступ к боту по Telegram-нику",
    description=(
        "Приглашение: человек с этим ником получит доступ к боту при первом "
        "`/start`. Ник нормализуется: без `@`, в нижнем регистре."
    ),
    status_code=status.HTTP_201_CREATED,
    response_model=TelegramInviteCreatedResponse,
    responses={
        400: {"model": ErrorResponse, "description": "Этот ник уже приглашён"},
    },
)
@inject
def invite(
    command: TelegramInvitePublicCommand,
    service: TelegramAccountsService = Depends(
        Provide[Container.telegram_accounts_service]
    ),
) -> TelegramInviteCreatedResponse:
    account_id = service.invite(command)
    return TelegramInviteCreatedResponse(
        message="Invite created", telegram_account_id=account_id
    )


@router.get(
    "/telegram-accounts",
    summary="Список доступов к боту",
    description=(
        "Сначала приглашения, по которым ещё не заходили (`telegramId` = null), "
        "затем привязанные аккаунты."
    ),
    response_model=list[TelegramAccountDTO],
)
@inject
def list_accounts(
    query_service: TelegramAccountsQueryService = Depends(
        Provide[Container.telegram_accounts_query_service]
    ),
) -> list[TelegramAccountDTO]:
    return query_service.list_all()


@router.delete(
    "/telegram-accounts/{telegram_account_id}",
    summary="Отозвать доступ к боту",
    description=(
        "Удаляет приглашение. Если по нему уже заходили — удаляет и пользователя "
        "вместе с его списком и оценками. **Операция необратима.**"
    ),
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    responses={404: {"model": ErrorResponse, "description": "Доступ не найден"}},
)
@inject
def revoke(
    telegram_account_id: Annotated[UUID, Path(description="`telegramAccountId`")],
    service: TelegramAccountsService = Depends(
        Provide[Container.telegram_accounts_service]
    ),
) -> Response:
    service.revoke(telegram_account_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/telegram/login",
    summary="Вход пользователя бота",
    description=(
        "Вызывается ботом на `/start`. Находит пользователя по `telegramId`; при "
        "первом входе привязывает приглашение по `telegramUsername` и создаёт "
        "пользователя (`name` — `firstName`, `userName` — ник). Без приглашения — 403."
    ),
    response_model=TelegramLoginDTO,
    responses={403: {"model": ErrorResponse, "description": "Нет доступа к боту"}},
)
@inject
def login(
    command: TelegramLoginPublicCommand,
    service: TelegramAccountsService = Depends(
        Provide[Container.telegram_accounts_service]
    ),
) -> TelegramLoginDTO:
    return service.login(command)
