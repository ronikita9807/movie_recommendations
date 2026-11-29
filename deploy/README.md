# Деплой на сервер (Hetzner Cloud)

Схема: GitHub Actions после зелёного CI на `main` собирает образ, пушит его в GHCR
(`ghcr.io/ronikita9807/movie_recommendations:<sha>` и `:latest`), копирует
`deploy/compose.prod.yml` на сервер и делает `docker compose pull && up -d`.
Миграции применяет одноразовый сервис `migrate` перед стартом `api`.

API наружу **не открыт**: слушает `127.0.0.1:8000`, доступ — через SSH-туннель.
Наружу открыт только SSH.

На сервере:

```
/opt/movies/
├── compose.yaml   # кладёт workflow (копия deploy/compose.prod.yml)
├── .env           # секреты, создаётся вручную (deploy/.env.prod.example)
└── data/          # movies_dataset.csv, заливается вручную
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
nano /opt/movies/.env    # POSTGRES_PASSWORD и API_KEY: python3 -c "import secrets; print(secrets.token_hex(32))"
```

## 5. Первый деплой

1. Смержить ветку в `main` → после CI запустится workflow **Deploy**
   (или вручную: Actions → Deploy → Run workflow).
2. **Образ в GHCR по умолчанию приватный** — после первой сборки открыть
   GitHub → профиль → Packages → `movie_recommendations` → Package settings →
   Change visibility → Public (репозиторий и так публичный). Затем перезапустить
   упавший job `deploy`. Альтернатива — `docker login ghcr.io` на сервере с PAT
   (`read:packages`).

## 6. Доступ к API и наполнение каталога

```bash
ssh -N -L 8000:127.0.0.1:8000 deploy@<IP>   # туннель, держать открытым
```

Swagger: http://localhost:8000/docs → **Authorize** → `API_KEY` из `/opt/movies/.env`.

Первичное наполнение (как локально): `POST /update-movies`, затем
`POST /update-movies-vectors` — на CPU сервера это порядка 1–2 ч, повторный запуск
продолжает прерванное. Можно вместо этого перенести готовую локальную базу:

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

# откат на предыдущий образ (sha коммита из main)
IMAGE_TAG=<sha> docker compose up -d
```

Логи контейнеров ротируются (5 × 10 MB на сервис). Бэкапов БД пока нет.
