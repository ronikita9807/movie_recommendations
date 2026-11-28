# app/main.py

from fastapi import FastAPI

from apps.routers import base, movies, reviews, users

app = FastAPI()

app.include_router(base.router)
app.include_router(movies.router, tags=["movies"])
app.include_router(users.router, tags=["users"])
app.include_router(reviews.router, tags=["reviews"])
