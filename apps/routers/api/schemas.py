from pydantic import UUID4, BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

from apps.reviews.core.ports.dto.review import ReviewDTO


class MessageResponse(BaseModel):
    message: str = Field(..., examples=["Saved successfully"])


class ErrorResponse(BaseModel):
    detail: str = Field(..., examples=["Review not found"])


class UserCreatedResponse(MessageResponse):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    user_id: UUID4 = Field(..., examples=["3f2b8c1e-5d4a-4e8b-9c7d-1a2b3c4d5e6f"])


class ReviewsResponse(BaseModel):
    reviews: list[ReviewDTO]
