from pydantic import BaseModel, Field


class MessageResponse(BaseModel):
    message: str = Field(..., examples=["Saved successfully"])


class ErrorResponse(BaseModel):
    detail: str = Field(
        ...,
        examples=[
            "Duplicate key error: " "duplicate key value violates unique constraint ..."
        ],
    )
