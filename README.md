# Movies Recommendations

FastAPI-сервис для поиска фильмов по названию и по смысловому описанию сюжета
(семантический поиск по эмбеддингам). Описание можно писать по-русски или
по-английски (модель мультиязычная, сюжеты в датасете — на английском). Есть заготовка под пользователей и отзывы,
на основе которых в будущем планируется персональная рекомендация.

## Стек

- Python 3.14
- FastAPI + Uvicorn
- PostgreSQL 17 + расширение [pgvector](https://github.com/pgvector/pgvector) ≥ 0.5 (cosine distance, индекс HNSW)
- SQLAlchemy 2 + Alembic
- dependency-injector (DI-контейнер)
- Pydantic 2
- [fastembed](https://github.com/qdrant/fastembed) (ONNX Runtime, без torch) + модель
  [`google/embeddinggemma-300m`](https://huggingface.co/google/embeddinggemma-300m), 768-мерные вектора

## Как работает поиск по описанию

1. `POST /update-movies` читает CSV с датасетом и сохраняет фильмы в таблицу `movie`.
2. `POST /update-movies-vectors` (в фоне) или `python -m apps.cli vectorize` считает
   эмбеддинг сюжета каждого фильма моделью
   EmbeddingGemma (первые 512 токенов сюжета, префикс документа
   `title: none | text: `) и сохраняет его в `movie_vector.vector` (`vector(768)`).
3. `GET /movies/search?q=...` считает эмбеддинг запроса (префикс
   `task: search result | query: `) и ищет 10 ближайших фильмов оператором `<=>`
   (cosine distance) по HNSW-индексу `vector_cosine_ops` с `hnsw.ef_search = 400`
   (по умолчанию 40 находит лишь ~85% настоящего топ-10, 400 — 99%, ~4 мс).

### Выбор модели

Модель выбрана замером: 30 описаний известных фильмов своими словами (на
английском и те же на русском), поиск среди сюжетов датасета, метрики — доля
запросов, где нужный фильм первый (hit@1) / в топ-10 (hit@10), и MRR.

| Модель | EN hit@10 | EN MRR | RU hit@10 | RU MRR |
|--------|-----------|--------|-----------|--------|
| word2vec GoogleNews (прежняя) | 47%¹ | 0.24¹ | — | — |
| bge-small-en-v1.5 | 87% | 0.72 | 0% | 0.00 |
| paraphrase-multilingual-MiniLM-L12-v2 | 60% | 0.42 | 50% | 0.30 |
| multilingual-e5-large | 87% | 0.69 | 70% | 0.38 |
| **embeddinggemma-300m** (512 токенов) | **100%** | **0.93** | **93%** | **0.83** |

Подвыборка: 30 целевых фильмов + 5000 случайных; ¹ — на всём каталоге (34 886),
там цифры ниже. На всём каталоге через API embeddinggemma даёт: EN — hit@1 67%,
hit@10 97%; RU — hit@1 60%, hit@10 83% (word2vec: EN hit@1 13%, hit@10 47%).
Запрос — ~40–50 мс. Сюжеты обрезаются до 512 токенов: качество как при 2048, а расчёт
всего каталога в ~5 раз быстрее и требует в ~4 раза меньше памяти. Размерность 768:
укороченные (Matryoshka) 512/256 заметно хуже на русских запросах.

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
│   │   └── service/     # бизнес-логика + data/ с датасетом
│   └── infra/
│       ├── embeddings/  # TextVectorizer на fastembed (EmbeddingGemma)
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
uv sync              # создаст .venv (Python 3.14) и поставит runtime + dev-зависимости
uv sync --no-dev     # только runtime (так ставится в Docker)
```

Модель эмбеддингов (~1.2 GB) скачивается с Hugging Face при первом обращении к
поиску или векторизации и кэшируется в `MODELS_CACHE_DIR`. Драйвер БД — `psycopg2-binary`.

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
| `TMDB_API_TOKEN` | нет | API Read Access Token TMDB: `import-tmdb` и поиск в TMDB тайтлов, которых нет в каталоге (поиск по названию, импорт списка); без него — только свой каталог |
| `ANTHROPIC_API_KEY` | нет | ключ Claude API для импорта списка из текста; без него текст разбирается по строкам |
| `ANTHROPIC_MODEL` | нет | модель для импорта, по умолчанию `claude-haiku-5-5` (самая дешёвая) |
| `LLM_IMPORTS_PER_DAY` | нет | разборов через Claude на пользователя за 24 часа, по умолчанию 5; дальше — по строкам |
| `MOVIES_DATA_DIR` | нет | папка с CSV, по умолчанию `apps/movies/core/service/data` |
| `MODELS_CACHE_DIR` | нет | куда скачивается модель эмбеддингов, по умолчанию `~/.cache/movies-recommendations/models` |

Для локального запуска:

```bash
cp .env.example .env
```

## Данные

Датасет не хранится в git и не попадает в Docker-образ: скачайте
[Wikipedia Movie Plots](https://www.kaggle.com/datasets/jrobischon/wikipedia-movie-plots)
и положите как `apps/movies/core/service/data/movies_dataset.csv` (или в
`MOVIES_DATA_DIR`). Имя файла должно совпадать в точности.

Файл `GoogleNews-vectors-negative300.bin` прежней модели больше не нужен — его можно удалить.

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
  Векторизация идёт в фоне (ответ 202 сразу), ход — `GET /movies-vectors/status`.
  Пока она идёт, `DELETE /movies` и `DELETE /movies-vectors` отвечают 409. При
  остановке сервиса посчитанные пачки сохраняются, следующий запуск продолжит.
- То же без HTTP, с прогрессом в консоли (удобно для первого полного расчёта):

  ```bash
  uv run python -m apps.cli load-movies
  uv run python -m apps.cli vectorize      # Ctrl+C — можно продолжить позже
  # в Docker:
  docker compose run --rm api python -m apps.cli vectorize
  ```
- После смены модели эмбеддингов (или её параметров в
  `apps/movies/infra/embeddings/fastembed_vectorizer.py`) вектора нужно пересчитать:
  `DELETE /movies-vectors`, затем `POST /update-movies-vectors`. Смешивать вектора
  разных моделей нельзя. Миграция `f7c2a9d3b1e5` (переход с word2vec) удаляет
  старые вектора сама.
- Все эндпоинты API требуют заголовок `X-API-Key: <API_KEY>` (иначе 401). Swagger
  (`/docs`, `/ui`) открыт: ключ вводится через кнопку **Authorize**.
- JSON — camelCase (`userId`, `movieId`, `releaseYear`…). Ошибки: `{"detail": "..."}`,
  401 — нет или неверный API-ключ, 403 — нет доступа к боту, 404 — не найдено, 400 — уже существует,
  409 — конфликт состояния, 422 — невалидный ввод.

> Модель загружается при первом обращении к поиску по описанию или к векторизации
> (в первый раз ещё и скачивается, ~1.2 GB). Поиск по готовым векторам — десятки
> миллисекунд на запрос.

## API

| Метод | Путь | Описание |
|-------|------|----------|
| POST | `/update-movies` | Загрузить фильмы из CSV в БД (один раз; если каталог уже загружен — 409) |
| POST | `/update-movies-vectors` | Запустить в фоне расчёт эмбеддингов для фильмов без них, 202 + статус (если уже идёт — просто статус; прерванный запуск продолжается; весь каталог — ~1–1.5 ч на CPU, ~2 GB памяти) |
| GET | `/movies-vectors/status` | Статус векторизации: `idle`/`running`/`succeeded`/`failed`/`stopped`, прогресс `vectorizedMovies`/`totalMovies` |
| DELETE | `/movies` | Удалить все фильмы (каскадно удаляет отзывы); 409, пока идёт векторизация |
| DELETE | `/movies-vectors` | Удалить все эмбеддинги; 409, пока идёт векторизация |
| GET | `/movies/by_name/{name}?limit=` | Поиск по подстроке в названии (без учёта регистра, trigram-индекс): сначала точное совпадение, затем по началу названия; `limit` 1–200, по умолчанию 50 |
| GET | `/movies/search?q=&limit=` | Семантический поиск по описанию (RU/EN), `limit` фильмов по релевантности (1–50, по умолчанию 10). Старые пути `/movies/by_description/{description}` и `/movies/by_desription/…` — deprecated |
| GET | `/movies/{movieId}` | Фильм по id |
| POST | `/user` | Создать пользователя (`userName` уникален, `surname` и `email` необязательны), возвращает `userId` |
| GET | `/users/{userId}` | Пользователь по id |
| GET | `/users?name=` | Поиск пользователей по подстроке `userName` |
| DELETE | `/users` | Удалить всех пользователей |
| POST | `/review` | Создать отзыв (один на пару пользователь/фильм, `score` 1–10) |
| GET | `/review?userId=&movieId=` | Отзыв пользователя к фильму |
| PATCH | `/review` | Обновить отзыв |
| DELETE | `/review` | Удалить отзыв пользователя к фильму |
| GET | `/reviews/by_user_name/{name}` | Отзывы пользователя |
| DELETE | `/reviews` | Удалить все отзывы |
| GET | `/users/{userId}/watchlist?status=&limit=&offset=` | Список фильмов пользователя: «смотрю» → «хочу» → «посмотрел», с `myScore`; `total` для листания |
| GET | `/users/{userId}/watchlist/{movieId}` | Фильм в списке (статус, оценка) |
| PUT | `/users/{userId}/watchlist/{movieId}` | Добавить в список или сменить статус: `planned` / `watching` / `watched` |
| DELETE | `/users/{userId}/watchlist/{movieId}` | Убрать из списка (оценка сохраняется) |
| PUT | `/users/{userId}/ratings/{movieId}` | Оценка 1–10 (текст необязателен), фильм отмечается «посмотрел» |
| POST | `/users/{userId}/watchlist/import` | Добавить в список фильмы из текста со статусом `status`: `added` / `alreadyInList` / `notFound` |
| POST | `/users/{userId}/watchlist/bulk` | Добавить несколько фильмов одной транзакцией; уже бывшие в списке пропускаются |
| POST | `/telegram-accounts` | Выдать доступ к боту по Telegram-нику (приглашение), 201 |
| GET | `/telegram-accounts` | Приглашения и привязанные Telegram-аккаунты |
| DELETE | `/telegram-accounts/{telegramAccountId}` | Отозвать доступ; если по нему заходили — удаляется пользователь со списком и оценками |
| POST | `/telegram/login` | Вход из бота на `/start`: по `telegramId`, при первом входе — по приглашению; без доступа 403 |

## Каталог: фильмы и сериалы из TMDB

Кроме датасета Википедии (только фильмы, длинные сюжеты), каталог пополняется из
[TMDB](https://www.themoviedb.org): популярные фильмы и сериалы с русскими названиями и
описаниями, рейтингом TMDB, режиссёрами/создателями, числом сезонов.

```bash
uv run python -m apps.cli import-tmdb --movies 20000 --series 10000   # нужен TMDB_API_TOKEN
uv run python -m apps.cli vectorize                                    # вектора для новых
```

Каталог поддерживается в актуальном состоянии сервисом `worker` (`python -m apps.worker`,
в Docker — профиль `worker`). Каждую ночь в `CATALOG_SYNC_AT` (по умолчанию 04:00,
`CATALOG_SYNC_TIMEZONE` — Europe/Helsinki) он:
- добавляет тайтлы, попавшие в топ (`CATALOG_SYNC_MOVIES` / `CATALOG_SYNC_SERIES`, 20 000 / 10 000);
- заново загружает `CATALOG_REFRESH_PER_RUN` (2000) записей, синхронизированных раньше всех,
  — весь каталог обновляется примерно за 2 недели (условия TMDB: данные не старше 6 месяцев);
  у тайтлов со сменившимся описанием вектор сбрасывается;
- просит API (`POST /update-movies-vectors`) посчитать недостающие векторы.

Вручную то же самое: `uv run python -m apps.cli sync-catalog`.

- Популярные id берутся из ежедневного дампа TMDB, детали — одним запросом на тайтл.
- Повторный запуск безопасен: тайтлы сопоставляются по TMDB id и обновляются.
- Фильм из CSV с тем же названием и годом (если кандидат один) **связывается** с TMDB, а не
  дублируется, и сохраняет сюжет из Википедии — по нему поиск по описанию точнее.
- Поиск по названию ищет и по оригинальному, и по русскому названию.
- Для поиска по описанию векторизуется английский текст (сюжет из Википедии или описание
  TMDB); тайтлы без него в поиск по описанию не попадают.
- Условия TMDB: данные можно хранить не дольше 6 месяцев (`tmdb_synced_at`) и нужно
  указывать TMDB как источник (в боте — в /help и в карточках).

## Telegram-бот

`apps/bot/` — бот на [aiogram 3](https://docs.aiogram.dev/) (long polling). Это обычный
клиент API: ходит в него по HTTP с `X-API-Key`, своей бизнес-логики и доступа к БД
у него нет. Состояние (выбранный режим поиска, последний запрос) — в памяти процесса,
после перезапуска бот просто спросит режим ещё раз.

- Доступ — по приглашению: `POST /telegram-accounts` с `{"telegramUsername": "@nick"}`.
  Человек без приглашения на `/start` получает «Доступа нет. Напиши @…»
  (`ADMIN_CONTACT`). При первом входе создаётся пользователь, дальше он узнаётся по
  Telegram ID.
- Поиск: кнопки «🔎 По названию» / «📖 По описанию» (режим запоминается), по 5 результатов
  с «Ещё 5»; карточка фильма — статус в списке, оценка 1–10, «убрать / вернуть».
- «📋 Мой список» или `/list` — по 10 на страницу, фильтр по статусу.
- «📥 Импорт» или `/import` — выбрать статус и прислать свой список текстом (по названию на
  строку; номера, оценки и комментарии не мешают). Бот сразу добавляет всё найденное и
  присылает нумерованный список; «✏️ Убрать лишнее» — прислать номера (`3 17 10-15`), и они
  уйдут из списка. Не больше двух запросов к Claude на импорт (`ANTHROPIC_API_KEY`): разбор
  текста и выбор среди одноимённых тайтлов; без ключа или сверх лимита — по строкам.
- Админ (`ADMIN_TELEGRAM_IDS`): `/invite @ник1 @ник2` — выдать доступ, `/users` — кто
  имеет доступ (кнопка у ника — забрать), `/revoke @ник` — забрать доступ с
  подтверждением (список и оценки пользователя удаляются). Админу приглашение не нужно.

| Переменная | Обязательна | Описание |
|------------|-------------|----------|
| `TELEGRAM_BOT_TOKEN` | да | токен от @BotFather |
| `API_KEY` | да | тот же ключ, что у API |
| `API_BASE_URL` | нет | адрес API, по умолчанию `http://localhost:8000` (в Docker — `http://api:8000`) |
| `ADMIN_CONTACT` | нет | кому писать за доступом, по умолчанию `@ronikita` |
| `ADMIN_TELEGRAM_IDS` | нет | Telegram ID админов через запятую; им доступны `/invite`, `/users`, `/revoke` |

Локально — **отдельным тестовым ботом** (второй процесс с тем же токеном конфликтует
с продовым, Telegram отдаёт обновления только одному):

```bash
docker compose --profile bot up --build     # api + bot
# или без Docker, при запущенном API:
uv run python -m apps.bot
```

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

- **Unit** (`apps/tests/unit_tests`) — без БД и без скачивания модели: сервисы на
  in-memory фейках портов (`apps/tests/fakes.py`), `FastEmbedVectorizer` — на
  фейковой модели (префиксы, порядок, обрезка размерности и нормализация),
  `DatabaseSessionManager` — на SQLite, контракт OpenAPI (summary у каждой операции,
  примеры проходят валидацию своих моделей).
- **Integration** (`apps/tests/integration_tests`, маркер `integration`) — настоящий
  PostgreSQL + pgvector в Docker через [testcontainers](https://testcontainers.com/):
  миграции (upgrade → downgrade → upgrade, модели совпадают со схемой) и API через
  `TestClient` с подменой модели эмбеддингов и датасета фейками. Нужен запущенный Docker;
  без него эти тесты пропускаются (skip), а не падают.

`.env` для тестов не нужен: БД поднимается в контейнере.

## CI

GitHub Actions (`.github/workflows/pipeline.yml`, workflow **CI/CD**) на push в `main`
и на pull request:

- **lint** — `pre-commit run --all-files` (ruff, ruff format, mypy, pyright, `uv.lock`);
- **build** — образ собирается один раз (стадии `runtime` и `test` в `docker/Dockerfile`)
  и пушится в GHCR с тегом `sha-<commit>`;
- **test** — `pytest` целиком **внутри собранного образа**, включая интеграционные
  тесты (Postgres + pgvector через testcontainers);
- **smoke** — прод-compose (`deploy/compose.prod.yml`) с этим образом;
- на `main` — **deploy** того же образа по digest и **promote** `:latest` (см. «Деплой»).

Зависимости тестов — группа `test` в `pyproject.toml` (входит в `dev`).

## Docker

Весь стек — БД, миграции и API:

```bash
docker compose up --build
```

- `db` — PostgreSQL 17 + pgvector, данные в томе `postgres_data_pg17`;
- `migrate` — одноразовый `alembic upgrade head`, стартует после готовности БД;
- `api` — `uvicorn` на порту `API_PORT` (по умолчанию 8000), стартует после
  успешных миграций; папка с данными монтируется с хоста в `/data` (read-only),
  модель эмбеддингов скачивается при первом обращении в том `models_cache`.

Только образ:

```bash
docker build -f docker/Dockerfile -t movies-recommendations .
```

## Деплой

Прод — один сервер Hetzner Cloud с Docker Compose (`deploy/compose.prod.yml`).
После зелёных проверок на `main` workflow **CI/CD** выкатывает на сервер по SSH
тот же образ, что прошёл тесты (по digest, без пересборки), с автооткатом, если новый
API не поднялся. API наружу не открыт — доступ через SSH-туннель. Настройка сервера и секретов — [deploy/README.md](deploy/README.md).

`GET /health` — публичная liveness-проверка (без ключа, вне OpenAPI), её используют
healthcheck контейнера и деплой.
