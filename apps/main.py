from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request, status
from fastapi.responses import JSONResponse

from apps.dependencies import Container
from apps.routers import base, movies, reviews, telegram, users, watchlists
from apps.routers.api.security import make_api_key_guard
from apps.shared.core.exceptions import (
    AppError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ObjectExistsException,
)

# Instantiating the container wires the router modules listed in its
# WiringConfiguration (Provide[...] markers in endpoint signatures).
container = Container()


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    yield
    # A running vectorization stops after its current batch; already saved
    # batches are kept and the next run continues from there. Do not wait for
    # long: the thread is a daemon and the batch in progress is simply redone.
    container.vectorization_job().stop(timeout=5)
    container.db().dispose()


app = FastAPI(lifespan=lifespan)

require_api_key = make_api_key_guard(
    lambda: container.settings().api_key.get_secret_value()
)
_protected = [Depends(require_api_key)]

app.include_router(base.router)  # docs UI stays public
app.include_router(movies.router, tags=["movies"], dependencies=_protected)
app.include_router(users.router, tags=["users"], dependencies=_protected)
app.include_router(reviews.router, tags=["reviews"], dependencies=_protected)
app.include_router(watchlists.router, tags=["watchlists"], dependencies=_protected)
app.include_router(telegram.router, tags=["telegram"], dependencies=_protected)

# Single place where domain errors become HTTP responses; services never raise
# HTTPException. 400 for "already exists" is kept for API compatibility.
_STATUS_BY_ERROR: dict[type[AppError], int] = {
    NotFoundError: status.HTTP_404_NOT_FOUND,
    ObjectExistsException: status.HTTP_400_BAD_REQUEST,
    ConflictError: status.HTTP_409_CONFLICT,
    ForbiddenError: status.HTTP_403_FORBIDDEN,
}


@app.exception_handler(AppError)
def handle_app_error(request: Request, error: AppError) -> JSONResponse:
    status_code = next(
        (code for cls, code in _STATUS_BY_ERROR.items() if isinstance(error, cls)),
        status.HTTP_400_BAD_REQUEST,
    )
    return JSONResponse(status_code=status_code, content={"detail": str(error)})
