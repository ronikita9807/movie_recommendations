from fastapi import APIRouter
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

router = APIRouter()


class HealthResponse(BaseModel):
    status: str


@router.get("/ui", include_in_schema=False)
def custom_swagger_ui() -> HTMLResponse:
    return get_swagger_ui_html(openapi_url="/openapi.json", title="Custom Swagger UI")


# Liveness probe for Docker healthchecks and deploy smoke tests: public and kept
# out of the OpenAPI schema (every documented operation requires the API key).
# It does not touch the database or the embedding model on purpose.
@router.get("/health", include_in_schema=False)
def health() -> HealthResponse:
    return HealthResponse(status="ok")
