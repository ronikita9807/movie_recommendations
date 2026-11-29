from pydantic import ConfigDict

from apps.shared.core.domain.base import BaseDTOModel


class ReviewDTO(BaseDTOModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "userName": "harry",
                    "movieName": "Titanic",
                    "text": "Magic!",
                    "score": 9,
                }
            ]
        }
    )

    user_name: str
    movie_name: str
    text: str | None
    score: int
