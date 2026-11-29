from pydantic import UUID4, ConfigDict

from apps.shared.core.domain.base import BaseDTOModel


class UserDTO(BaseDTOModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "userId": "3f2b8c1e-5d4a-4e8b-9c7d-1a2b3c4d5e6f",
                    "name": "Harry",
                    "surname": "Potter",
                    "userName": "harry",
                    "email": "harry@example.com",
                }
            ]
        }
    )

    user_id: UUID4
    name: str
    surname: str | None
    user_name: str
    email: str | None
