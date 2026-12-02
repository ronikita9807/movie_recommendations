# Деплой на сервер (Hetzner Cloud)

Схема (`.github/workflows/pipeline.yml`, workflow **CI/CD**) — один образ на коммит,
собирается **один раз** и дальше не пересобирается:

```
lint ───────────────────────────────┐
build ─┬─ test  (pytest в образе) ──┼─ deploy (только main) ─ promote :latest
       └─ smoke (прод-compose в CI) ┘
```

- **build** (ARM-раннер) — образ `runtime` → `ghcr.io/ronikita9807/movie_recommendations:sha-<commit>`
  и `test` (те же слои + pytest) → `:sha-<commit>-test`;
- **test** — `pytest` внутри `:sha-<commit>-test`, integration-тесты обязательны
  (без Docker — падение, а не skip);
- **smoke** — `deploy/compose.prod.yml` с этим образом: миграции, `/health`, 401 без
  ключа, запрос с ключом;
- **deploy** — на сервер едет тот же образ **по digest**: `deploy/deploy.sh` делает
  pull → миграции → пересоздание `api` → ждёт `/health` → пересоздание `bot` →
  прогревает модель. Если новый `api` не поднялся — возвращает предыдущий образ
  (`api` и `bot`; простой — секунды);
- **promote** — `:latest` переставляется на задеплоенный digest.

Миграции применяются, пока работает старая версия, и при откате не откатываются —
каждая миграция должна быть совместима с предыдущим релизом (expand → contract).

API наружу **не открыт**: слушает `127.0.0.1:8000`, доступ — через SSH-туннель.
Наружу открыт только SSH.

На сервере:

```
/opt/movies/
├── compose.yaml     # кладёт workflow (копия deploy/compose.prod.yml)
├── deploy.sh        # кладёт workflow (копия deploy/deploy.sh)
├── .deployed-image  # образ@digest текущего релиза (пишет deploy.sh)
├── .env             # секреты, создаётся вручную (deploy/.env.prod.example)
└── data/            # movies_dataset.csv, заливается вручную
```

Тома Docker: `postgres_data` (БД) и `models_cache` (модель эмбеддингов, ~1.2 GB,
скачивается при первом обращении к поиску/векторизации).

## 1. Сервер

1. Зарегистрироваться на https://accounts.hetzner.com/signUp, подтвердить почту
   и платёжные данные. Затем Cloud Console: https://console.hetzner.cloud →
   создать проект.
2. **Security → SSH keys** — добавить свой публичный ключ. Отдельный под этот сервер:
   `ssh-keygen -t ed25519 -f ~/.ssh/id_ed25519_hetzner -C "hetzner-movies"`, в Hetzner
   вставить содержимое `~/.ssh/id_ed25519_hetzner.pub`.
3. **Firewalls → Create firewall**: inbound — только TCP 22 (и ICMP, если нужен ping).
4. **Servers → Add server**:
   - Location: Falkenstein / Nuremberg / Helsinki;
   - Image: Ubuntu 24.04;
   - Type: Shared vCPU, **Arm64** (CAX), 4–8 GB RAM — образ собирается под arm64;
   - Networking: Public IPv4 + IPv6;
   - SSH key — свой; Firewall — созданный выше; Backups — выключено.
5. Зайти: `ssh -i ~/.ssh/id_ed25519_hetzner root@<IP>`.

## 2. Первичная настройка (один раз, под root)

```bash
apt-get update && apt-get -y upgrade

# Docker Engine + compose plugin (официальный скрипт)
curl -fsSL https://get.docker.com | sh

# Swap 2 GB — запас памяти на время векторизации каталога
fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile
echo '/swapfile none swap sw 0 0' >> /etc/fstab

# Пользователь для деплоя: без пароля, только ключ, в группе docker
adduser --disabled-password --gecos "" deploy
usermod -aG docker deploy
install -d -m 700 -o deploy -g deploy /home/deploy/.ssh
install -d -o deploy -g deploy /opt/movies /opt/movies/data

# Вход по паролю запрещён (Hetzner с SSH-ключом и так его выключает — проверить)
grep -ri '^PasswordAuthentication' /etc/ssh/sshd_config /etc/ssh/sshd_config.d/
```

Автоматические security-обновления в Ubuntu включены по умолчанию
(`unattended-upgrades`).

## 3. Ключ для GitHub Actions

Отдельный ключ только для деплоя (не свой личный). Локально:

```bash
ssh-keygen -t ed25519 -f ~/.ssh/movies_deploy -N "" -C "github-actions-deploy"

# Разрешить вход под deploy этим ключом и своим личным (для туннеля и scp)
cat ~/.ssh/movies_deploy.pub ~/.ssh/id_ed25519_hetzner.pub | ssh root@<IP> \
  'install -m 600 -o deploy -g deploy /dev/stdin /home/deploy/.ssh/authorized_keys'

ssh -i ~/.ssh/movies_deploy deploy@<IP> docker ps   # проверка
ssh-keyscan -t ed25519 <IP>                          # строка для SSH_KNOWN_HOSTS
```

GitHub → репозиторий → **Settings → Environments → New environment** `production` →
**Environment secrets**:

| Секрет | Значение |
|---|---|
| `SSH_HOST` | IP сервера |
| `SSH_USER` | `deploy` |
| `SSH_PRIVATE_KEY` | содержимое `~/.ssh/movies_deploy` (приватный ключ целиком) |
| `SSH_KNOWN_HOSTS` | вывод `ssh-keyscan -t ed25519 <IP>` |

## 4. Секреты и данные на сервере

```bash
# локально
scp deploy/.env.prod.example deploy@<IP>:/opt/movies/.env
scp apps/movies/core/service/data/movies_dataset.csv deploy@<IP>:/opt/movies/data/

# на сервере (deploy@)
chmod 600 /opt/movies/.env
nano /opt/movies/.env    # POSTGRES_PASSWORD, API_KEY и TELEGRAM_BOT_TOKEN (от @BotFather); значения: python3 -c "import secrets; print(secrets.token_hex(32))"
```

## 5. Первый деплой

1. **Образ в GHCR по умолчанию приватный** — после первой сборки (подойдёт и
   прогон на PR) открыть GitHub → профиль → Packages → `movie_recommendations` →
   Package settings → Change visibility → Public (репозиторий и так публичный),
   иначе сервер не сможет его скачать. Альтернатива — `docker login ghcr.io` на
   сервере с PAT (`read:packages`).
2. Смержить PR в `main` → workflow **CI/CD** соберёт, проверит и задеплоит
   (повторить вручную: Actions → CI/CD → Run workflow на `main`).

## 6. Доступ к API и наполнение каталога

```bash
ssh -N -L 8000:127.0.0.1:8000 deploy@<IP>   # туннель, держать открытым
```

Swagger: http://localhost:8000/docs → **Authorize** → `API_KEY` из `/opt/movies/.env`.

Первичное наполнение:

```bash
# на сервере (deploy@): CSV -> таблица movie
cd /opt/movies && docker compose run --rm api python -m apps.cli load-movies
```

Фильмы и сериалы из TMDB (нужен `TMDB_API_TOKEN` в `.env`; ~30 000 тайтлов — порядка
получаса, повторный запуск обновляет, а не дублирует):

```bash
cd /opt/movies && docker compose run --rm --no-deps api \
  python -m apps.cli import-tmdb --movies 20000 --series 10000
```

Дальше каталог обновляет сервис `worker` каждую ночь в 04:00 по Хельсинки (новые популярные
тайтлы, обновление самых старых записей, векторы через api); логи —
`docker compose logs worker`. Запустить синк вручную:
`docker compose run --rm --no-deps worker python -m apps.cli sync-catalog`.

Затем в Swagger `POST /update-movies-vectors` — векторизация идёт в фоне внутри `api`
(та же загруженная модель, отдельный процесс на 4 GB RAM держать не стоит),
прогресс — `GET /movies-vectors/status`. На CPU сервера это порядка 1–2 ч; прерванный
запуск продолжается с места остановки. Можно вместо этого перенести готовую локальную базу:

```bash
# локально
docker compose exec -T db pg_dump -U postgres -Fc --no-owner pet_project_db > movies.dump
scp movies.dump deploy@<IP>:/opt/movies/
# на сервере
cd /opt/movies && docker compose exec -T db pg_restore -U movies -d movies --no-owner --clean --if-exists < movies.dump
```

(версия схемы в дампе должна совпадать с задеплоенной: `alembic upgrade head` локально перед дампом).

## Эксплуатация

```bash
cd /opt/movies
docker compose ps
docker compose logs -f api
docker compose restart api

cat .deployed-image   # что сейчас задеплоено

# ручной откат на любой прошлый образ (тег sha-<commit> или @digest из GHCR)
bash deploy.sh ghcr.io/ronikita9807/movie_recommendations:sha-<commit>
```

Без `APP_IMAGE` compose берёт локальный `:latest` — `deploy.sh` после успешной выкатки
ставит этот тег на задеплоенный образ, так что ручные `docker compose run ...` запускают
ту же версию, что работает в проде. Старые образы удаляются при каждом деплое.

Логи контейнеров ротируются (5 × 10 MB на сервис). Бэкапов БД пока нет.
