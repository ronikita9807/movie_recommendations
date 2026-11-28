# Movies Recommendations

FastAPI-сервис для поиска фильмов по названию и по смысловому описанию сюжета
(семантический поиск по эмбеддингам). Есть заготовка под пользователей и отзывы,
на основе которых в будущем планируется персональная рекомендация.

## Стек

- Python 3.12
- FastAPI + Uvicorn
- PostgreSQL 15 + расширение [pgvector](https://github.com/pgvector/pgvector) (cosine distance, индекс `ivfflat`)
- SQLAlchemy 2 + Alembic
- dependency-injector (DI-контейнер)
- Pydantic 2
- spaCy (`en_core_web_sm`, лемматизация) + gensim (Word2Vec GoogleNews, 300-мерные вектора)

## Как работает поиск по описанию

1. `POST /update-movies` читает CSV с датасетом и сохраняет фильмы в таблицу `movie`.
2. `POST /update-movies-vectors` для каждого фильма лемматизирует сюжет (spaCy),
   убирает стоп-слова и пунктуацию, усредняет Word2Vec-вектора слов и сохраняет
   результат в `movie_vector.vector` (`vector(300)`).
3. `GET /movies/by_desription/{description}` строит такой же вектор для запроса
   и ищет 10 ближайших фильмов оператором `<=>` (cosine distance) в pgvector.

## Структура проекта

```
apps/
├── main.py              # FastAPI-приложение, подключение роутеров
├── dependencies.py      # DI-контейнер (dependency-injector)
├── mappers.py           # регистрация всех ORM-моделей (используется Alembic)
├── routers/             # HTTP-слой: movies, users, reviews, base (/ui)
├── movies/              # bounded context «фильмы»
│   ├── core/
│   │   ├── domain/      # доменные модели (pydantic)
│   │   ├── ports/       # протоколы репозиториев/query-сервисов, DTO
│   │   └── service/     # бизнес-логика + data/ с датасетом и w2v-моделью
│   └── infra/
│       ├── persistence/ # ORM-модели, (де)сериализаторы, SQL-репозитории
│       └── queries/     # SQL query-сервисы (чтение)
├── users/               # то же для пользователей
├── reviews/             # то же для отзывов
├── shared/              # базовые классы, подключение к БД, исключения
└── tests/
alembic/                 # миграции
docker/Dockerfile
docker-compose.yml       # PostgreSQL для локальной разработки
```

Архитектура — порты и адаптеры (hexagonal): `core` не зависит от `infra`,
реализации подставляются через `apps/dependencies.py`.

## Установка

Зависимости управляются [uv](https://docs.astral.sh/uv/): список — в `pyproject.toml`,
точные версии — в `uv.lock` (коммитится в git).

```bash
uv sync              # создаст .venv (Python 3.12) и поставит runtime + dev-зависимости
uv sync --no-dev     # только runtime (так ставится в Docker)
```

Модель spaCy `en_core_web_sm` ставится как обычная зависимость, отдельный
`spacy download` не нужен. Драйвер БД — `psycopg2-binary`.

Работа с зависимостями:

```bash
uv add <package>           # runtime-зависимость
uv add --dev <package>     # dev-зависимость
uv lock --upgrade-package <package>   # обновить один пакет
```

## Данные

Файлы данных не хранятся в git, их нужно скачать вручную и положить в
`apps/movies/core/service/data/`:

| Файл | Источник |
|------|----------|
| `movies_dataset.csv` | https://www.kaggle.com/datasets/jrobischon/wikipedia-movie-plots |
| `GoogleNews-vectors-negative300.bin` (~3.4 GB) | https://www.kaggle.com/datasets/leadbest/googlenewsvectorsnegative300 |

Имена файлов должны совпадать в точности (регистр важен).

## База данных

Поднять PostgreSQL:

```bash
docker compose up -d db
```

Параметры подключения захардкожены в `alembic.ini` и
`apps/shared/infra/persistence/database/base.py`:
`postgresql+psycopg2://postgres:password@localhost:5432/pet_project_db`.

> ⚠️ Миграции выполняют `CREATE EXTENSION vector`, а образ `postgres:15` из
> `docker-compose.yml` не содержит pgvector. Нужен образ с расширением,
> например `pgvector/pgvector:pg15`.

### Миграции

```bash
uv run alembic upgrade head                              # применить
uv run alembic revision --autogenerate -m "comment"      # создать новую
```

## Запуск

```bash
uv run uvicorn apps.main:app --reload
```

- Swagger: http://localhost:8000/docs (кастомный — http://localhost:8000/ui)
- Первичное наполнение: `POST /update-movies`, затем `POST /update-movies-vectors`.
- JSON — camelCase (`userId`, `movieId`, `releaseYear`…). Ошибки: `{"detail": "..."}`,
  404 — не найдено, 400 — уже существует, 409 — конфликт состояния, 422 — невалидный ввод.

> Загрузка Word2Vec-модели занимает заметное время и ~3.5 GB памяти — она
> происходит при первом обращении к сервису векторизации.

## API

| Метод | Путь | Описание |
|-------|------|----------|
| POST | `/update-movies` | Загрузить фильмы из CSV в БД (один раз; если каталог уже загружен — 409) |
| POST | `/update-movies-vectors` | Сгенерировать эмбеддинги для фильмов без них (повторный запуск безопасен, ~30 мин на весь каталог) |
| DELETE | `/movies` | Удалить все фильмы (каскадно удаляет отзывы) |
| DELETE | `/movies-vectors` | Удалить все эмбеддинги |
| GET | `/movies/by_name/{name}` | Поиск по подстроке в названии |
| GET | `/movies/by_description/{description}` | Семантический поиск по описанию, 10 фильмов по релевантности (старый путь `/movies/by_desription/…` — deprecated) |
| POST | `/user` | Создать пользователя (`userName` уникален), возвращает `userId` |
| DELETE | `/users` | Удалить всех пользователей |
| POST | `/review` | Создать отзыв (один на пару пользователь/фильм, `score` 1–10) |
| PATCH | `/review` | Обновить отзыв |
| DELETE | `/review` | Удалить отзыв пользователя к фильму |
| GET | `/reviews/by_user_name/{name}` | Отзывы пользователя |
| DELETE | `/reviews` | Удалить все отзывы |

## Качество кода

Настройки всех инструментов — в `pyproject.toml`.

| Инструмент | Назначение | Команда |
|------------|------------|---------|
| ruff | линтер + isort | `uv run ruff check . --fix` |
| ruff format | форматтер | `uv run ruff format .` |
| mypy | проверка типов (с плагином pydantic) | `uv run mypy` |
| pyright | проверка типов (режим `standard`) | `uv run pyright` |

### pre-commit

Хук запускает все проверки выше (плюс базовые: trailing whitespace, EOF, yaml/toml,
большие файлы, актуальность `uv.lock`) перед каждым коммитом.

```bash
uv run pre-commit install            # один раз после клонирования
uv run pre-commit run --all-files    # прогнать вручную по всему проекту
```

mypy и pyright запускаются через `uv run`, активировать `.venv` перед
`git commit` не нужно.

## Тесты

```bash
uv run pytest apps/tests
```

## Docker

```bash
docker build -f docker/Dockerfile -t movies-recommendations .
```
