# Movies Recommendations

FastAPI-сервис для поиска фильмов по названию и по смысловому описанию сюжета
(семантический поиск по эмбеддингам). Есть заготовка под пользователей и отзывы,
на основе которых в будущем планируется персональная рекомендация.

## Стек

- Python 3.13
- FastAPI + Uvicorn
- PostgreSQL 17 + расширение [pgvector](https://github.com/pgvector/pgvector) ≥ 0.5 (cosine distance, индекс HNSW)
- SQLAlchemy 2 + Alembic
- dependency-injector (DI-контейнер)
- Pydantic 2
- spaCy (`en_core_web_sm`, лемматизация) + gensim (Word2Vec GoogleNews, 300-мерные вектора)

## Как работает поиск по описанию

1. `POST /update-movies` читает CSV с датасетом и сохраняет фильмы в таблицу `movie`.
2. `POST /update-movies-vectors` для каждого фильма лемматизирует сюжет (spaCy),
   убирает стоп-слова и пунктуацию, усредняет Word2Vec-вектора слов и сохраняет
   результат в `movie_vector.vector` (`vector(300)`).
3. `GET /movies/by_description/{description}` строит такой же вектор для запроса
   и ищет 10 ближайших фильмов оператором `<=>` (cosine distance) по HNSW-индексу
   `vector_cosine_ops` (приближённый поиск, recall@10 ≈ 96% на этом датасете).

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
├── shared/              # базовые классы, сессии БД, исключения, settings.py
└── tests/
alembic/                 # миграции
docker/Dockerfile
docker-compose.yml       # db (Postgres + pgvector), migrate, api
```

Архитектура — порты и адаптеры (hexagonal): `core` не зависит от `infra`,
реализации подставляются через `apps/dependencies.py`.

## Установка

Зависимости управляются [uv](https://docs.astral.sh/uv/): список — в `pyproject.toml`,
точные версии — в `uv.lock` (коммитится в git).

```bash
uv sync              # создаст .venv (Python 3.13) и поставит runtime + dev-зависимости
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

## Конфигурация

Настройки читаются из переменных окружения и файла `.env` (`apps/shared/settings.py`):

| Переменная | Обязательна | Описание |
|------------|-------------|----------|
| `DATABASE_URL` | да | `postgresql+psycopg2://user:password@host:port/db`; используется и приложением, и Alembic |
| `API_KEY` | да | ключ доступа к API, ≥ 16 символов; клиенты передают его в заголовке `X-API-Key` |
| `MOVIES_DATA_DIR` | нет | папка с CSV и Word2Vec, по умолчанию `apps/movies/core/service/data` |

Для локального запуска:

```bash
cp .env.example .env
```

## Данные

Файлы данных не хранятся в git и не попадают в Docker-образ, их нужно скачать
вручную и положить в `apps/movies/core/service/data/` (или в `MOVIES_DATA_DIR`):

| Файл | Источник |
|------|----------|
| `movies_dataset.csv` | https://www.kaggle.com/datasets/jrobischon/wikipedia-movie-plots |
| `GoogleNews-vectors-negative300.bin` (~3.4 GB) | https://www.kaggle.com/datasets/leadbest/googlenewsvectorsnegative300 |

Имена файлов должны совпадать в точности (регистр важен).

## База данных

Поднять только PostgreSQL (образ `pgvector/pgvector:pg17`) для локальной разработки:

```bash
docker compose up -d db
```

Порт на хосте — `POSTGRES_PORT` (по умолчанию 5432).

### Переход с PostgreSQL 15 на 17 (существующая локальная база)

Каталоги данных разных major-версий PostgreSQL несовместимы, поэтому PG17 хранит
данные в новом томе `postgres_data_pg17`, а старый том `postgres_data` (PG15) не
используется. Перенести данные:

```bash
docker compose down                       # без -v: тома не удалять
scripts/upgrade_postgres_15_to_17.sh
docker compose up -d
```

Скрипт поднимает временный PG15 на старом томе, делает `pg_dump`, восстанавливает
дамп в PG17 и сверяет количество строк во всех таблицах. Старый том не изменяется
и остаётся резервной копией — удалите его вручную, когда убедитесь, что всё на
месте: `docker volume rm <project>_postgres_data`. Повторно скрипт не запишет данные
поверх непустой базы PG17.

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
- После обновления spaCy / модели `en_core_web_sm` / gensim / numpy вектора нужно
  пересчитать (`DELETE /movies-vectors`, затем `POST /update-movies-vectors`, ~15 мин):
  лемматизация меняется между версиями, и смешивать старые и новые вектора нельзя.
- Все эндпоинты API требуют заголовок `X-API-Key: <API_KEY>` (иначе 401). Swagger
  (`/docs`, `/ui`) открыт: ключ вводится через кнопку **Authorize**.
- JSON — camelCase (`userId`, `movieId`, `releaseYear`…). Ошибки: `{"detail": "..."}`,
  401 — нет или неверный API-ключ, 404 — не найдено, 400 — уже существует,
  409 — конфликт состояния, 422 — невалидный ввод.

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
| GET | `/users/{userId}` | Пользователь по id |
| GET | `/users?name=` | Поиск пользователей по подстроке `userName` |
| DELETE | `/users` | Удалить всех пользователей |
| POST | `/review` | Создать отзыв (один на пару пользователь/фильм, `score` 1–10) |
| GET | `/review?userId=&movieId=` | Отзыв пользователя к фильму |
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
uv run pytest                       # все тесты (~5 с)
uv run pytest -m "not integration"  # только unit, без Docker (~1.5 с)
```

- **Unit** (`apps/tests/unit_tests`) — без БД и без модели на 3.4 GB: сервисы на
  in-memory фейках портов (`apps/tests/fakes.py`), `VectorRepresentationService` —
  на крошечной сгенерированной word2vec-модели и настоящем spaCy,
  `DatabaseSessionManager` — на SQLite, контракт OpenAPI (summary у каждой операции,
  примеры проходят валидацию своих моделей).
- **Integration** (`apps/tests/integration_tests`, маркер `integration`) — настоящий
  PostgreSQL + pgvector в Docker через [testcontainers](https://testcontainers.com/):
  миграции (upgrade → downgrade → upgrade, модели совпадают со схемой) и API через
  `TestClient` с подменой word2vec и датасета фейками. Нужен запущенный Docker;
  без него эти тесты пропускаются (skip), а не падают.

`.env` для тестов не нужен: БД поднимается в контейнере.

## CI

GitHub Actions (`.github/workflows/ci.yml`) на push в `main` и на pull request:

- **lint** — `pre-commit run --all-files` (ruff, ruff format, mypy, pyright, `uv.lock`);
- **test** — `pytest` целиком, включая интеграционные тесты в Docker.

## Docker

Весь стек — БД, миграции и API:

```bash
docker compose up --build
```

- `db` — PostgreSQL 17 + pgvector, данные в томе `postgres_data_pg17`;
- `migrate` — одноразовый `alembic upgrade head`, стартует после готовности БД;
- `api` — `uvicorn` на порту `API_PORT` (по умолчанию 8000), стартует после
  успешных миграций; папка с данными монтируется с хоста в `/data` (read-only).

Контейнеру API нужно ~4 GB памяти после загрузки Word2Vec.

Только образ:

```bash
docker build -f docker/Dockerfile -t movies-recommendations .
```
