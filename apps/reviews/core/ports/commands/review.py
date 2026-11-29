from pydantic import UUID4, ConfigDict

from apps.reviews.core.domain.review import ReviewScore
from apps.shared.core.ports.commands import PublicCommand


class ReviewPublicCommand(PublicCommand):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "userId": "3f2b8c1e-5d4a-4e8b-9c7d-1a2b3c4d5e6f",
                    "movieId": "8a1d2c3b-4e5f-4a6b-8c7d-9e0f1a2b3c4d",
                    "text": "Magic!",
                    "score": 9,
                }
            ]
        }
    )

    user_id: UUID4
    movie_id: UUID4
    text: str | None = None
    # Validated here too, so invalid input is rejected with 422 at the API
    # boundary instead of failing later in the domain model.
    score: ReviewScore
