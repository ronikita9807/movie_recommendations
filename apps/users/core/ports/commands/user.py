from pydantic import ConfigDict

from apps.shared.core.ports.commands import PublicCommand


class UserPublicCommand(PublicCommand):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "name": "Harry",
                    "surname": "Potter",
                    "userName": "harry",
                    "email": "harry@example.com",
                }
            ]
        }
    )

    name: str
    surname: str | None = None
    user_name: str
    email: str | None = None
