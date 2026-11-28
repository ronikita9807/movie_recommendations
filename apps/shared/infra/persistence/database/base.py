from sqlalchemy.orm import DeclarativeBase

DATABASE_URL = "postgresql+psycopg2://postgres:password@localhost:5432/pet_project_db"


class Base(DeclarativeBase):
    pass
