from datetime import datetime

from pydantic import UUID4, ConfigDict

from apps.shared.core.domain.base import BaseDTOModel


class TelegramAccountDTO(BaseDTOModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "telegramAccountId": "0b8e9c2a-6f1d-4c3b-9a7e-5d4c3b2a1f0e",
                    "telegramUsername": "harry_potter",
                    "telegramId": 123456789,
                    "userId": "3f2b8c1e-5d4a-4e8b-9c7d-1a2b3c4d5e6f",
                    "createdAt": "2026-11-29T20:00:00Z",
                    "linkedAt": "2026-11-29T21:00:00Z",
                }
            ]
        }
    )

    telegram_account_id: UUID4
    telegram_username: str | None
    telegram_id: int | None
    user_id: UUID4 | None
    created_at: datetime
    linked_at: datetime | None


class TelegramLoginDTO(BaseDTOModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "userId": "3f2b8c1e-5d4a-4e8b-9c7d-1a2b3c4d5e6f",
                    "userName": "harry_potter",
                    "name": "Harry",
                }
            ]
        }
    )

    user_id: UUID4
    user_name: str
    name: str
