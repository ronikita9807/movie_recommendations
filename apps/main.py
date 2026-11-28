from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from apps.dependencies import Container
from apps.routers import base, movies, reviews, users
from apps.shared.core.exceptions import (
    AppError,
    ConflictError,
    NotFoundError,
    ObjectExistsException,
)

# Instantiating the container wires the router modules listed in its
# WiringConfiguration (Provide[...] markers in endpoint signatures).
container = Container()


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    yield
    container.db().dispose()


app = FastAPI(lifespan=lifespan)

app.include_router(base.router)
app.include_router(movies.router, tags=["movies"])
app.include_router(users.router, tags=["users"])
app.include_router(reviews.router, tags=["reviews"])

# Single place where domain errors become HTTP responses; services never raise
# HTTPException. 400 for "already exists" is kept for API compatibility.
_STATUS_BY_ERROR: dict[type[AppError], int] = {
    NotFoundError: status.HTTP_404_NOT_FOUND,
    ObjectExistsException: status.HTTP_400_BAD_REQUEST,
    ConflictError: status.HTTP_409_CONFLICT,
}


@app.exception_handler(AppError)
def handle_app_error(request: Request, error: AppError) -> JSONResponse:
    status_code = next(
        (code for cls, code in _STATUS_BY_ERROR.items() if isinstance(error, cls)),
        status.HTTP_400_BAD_REQUEST,
    )
    return JSONResponse(status_code=status_code, content={"detail": str(error)})
