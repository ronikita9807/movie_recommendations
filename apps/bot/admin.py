"""Admin commands: manage access to the bot without Swagger.

The router lets through admins only (by Telegram id from the settings) and is
included before the main one, so admins need no invite to manage access.
Updates from other users fall through to the main router.
"""

from collections.abc import Collection
from uuid import UUID

from aiogram import F, Router
from aiogram.filters import Command, CommandObject
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message

from apps.bot import keyboards, texts
from apps.bot.api_client import AlreadyExistsError, MoviesApiClient
from apps.bot.handlers import callback_message, edit
from apps.bot.keyboards import AccountsCb, AskRevokeCb, RevokeCb
from apps.bot.memory import BotMemory
from apps.users.core.domain.telegram_account import normalize_telegram_username
from apps.users.core.ports.dto.telegram_account import TelegramAccountDTO


def build_admin_router(
    api: MoviesApiClient, memory: BotMemory, admin_ids: Collection[int]
) -> Router:
    router = Router(name="admin")
    is_admin = F.from_user.id.in_(set(admin_ids))
    router.message.filter(is_admin)
    router.callback_query.filter(is_admin)

    async def find(account_id: UUID) -> TelegramAccountDTO | None:
        accounts = await api.list_accounts()
        return next((a for a in accounts if a.telegram_account_id == account_id), None)

    async def accounts_view(
        note: str | None = None,
    ) -> tuple[str, InlineKeyboardMarkup]:
        accounts = await api.list_accounts()
        return texts.accounts_list(accounts, note), keyboards.accounts(accounts)

    @router.message(Command("invite"))
    async def invite(message: Message, command: CommandObject) -> None:
        names = (command.args or "").replace(",", " ").split()
        if not names:
            await message.answer(texts.INVITE_USAGE)
            return
        invited: list[str] = []
        existing: list[str] = []
        invalid: list[str] = []
        for name in names:
            try:
                username = normalize_telegram_username(name)
            except ValueError:
                invalid.append(name)
                continue
            try:
                await api.invite(username)
            except AlreadyExistsError:
                existing.append(username)
            else:
                invited.append(username)
        await message.answer(texts.invite_results(invited, existing, invalid))

    @router.message(Command("users"))
    async def users(message: Message) -> None:
        text, markup = await accounts_view()
        await message.answer(text, reply_markup=markup)

    @router.message(Command("revoke"))
    async def revoke_command(message: Message, command: CommandObject) -> None:
        try:
            username = normalize_telegram_username(command.args or "")
        except ValueError:
            await message.answer(texts.REVOKE_USAGE)
            return
        accounts = await api.list_accounts()
        account = next((a for a in accounts if a.telegram_username == username), None)
        if account is None:
            await message.answer(texts.not_in_accounts(username))
            return
        await message.answer(
            texts.revoke_question(f"@{username}", account.linked_at is not None),
            reply_markup=keyboards.revoke_confirmation(account.telegram_account_id),
        )

    @router.callback_query(AccountsCb.filter())
    async def show_accounts(callback: CallbackQuery) -> None:
        await callback.answer()
        message = callback_message(callback)
        if message is not None:
            await edit(message, *await accounts_view())

    @router.callback_query(AskRevokeCb.filter())
    async def ask_revoke(callback: CallbackQuery, callback_data: AskRevokeCb) -> None:
        account = await find(callback_data.account_id)
        message = callback_message(callback)
        if account is None or message is None:
            await callback.answer(texts.ACCOUNT_GONE, show_alert=True)
            return
        await callback.answer()
        label = texts.account_label(account.telegram_username, account.telegram_id)
        await edit(
            message,
            texts.revoke_question(label, account.linked_at is not None),
            keyboards.revoke_confirmation(account.telegram_account_id),
        )

    @router.callback_query(RevokeCb.filter())
    async def revoke(callback: CallbackQuery, callback_data: RevokeCb) -> None:
        account = await find(callback_data.account_id)
        message = callback_message(callback)
        if account is None or message is None:
            await callback.answer(texts.ACCOUNT_GONE, show_alert=True)
            return
        await api.revoke(account.telegram_account_id)
        if account.telegram_id is not None:
            # Otherwise the bot keeps the deleted user cached until a restart.
            memory.users.pop(account.telegram_id, None)
        await callback.answer()
        label = texts.account_label(account.telegram_username, account.telegram_id)
        await edit(message, *await accounts_view(texts.revoked(label)))

    return router
