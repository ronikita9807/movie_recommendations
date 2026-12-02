#!/usr/bin/env bash
# Roll out an already tested image on the server; run by the CI/CD workflow over
# SSH from /opt/movies (see deploy/README.md).
#
#   deploy.sh <image@sha256:digest>
#
# Steps: pull -> db up -> migrations -> recreate api -> wait for /health ->
# recreate bot and worker. If the new api does not become healthy, the previous
# image is started again (api, bot, worker).
# Migrations are applied while the old api is still serving, and they are not
# rolled back, so every migration must stay compatible with the previous release
# (expand -> contract).
set -euo pipefail

NEW_IMAGE="${1:?usage: deploy.sh <image@digest>}"
STATE_FILE=.deployed-image
cd "$(dirname "$0")"

previous_image="$(cat "$STATE_FILE" 2>/dev/null || true)"

wait_healthy() {
  for _ in $(seq 1 30); do
    if curl -fsS --max-time 3 http://127.0.0.1:8000/health >/dev/null 2>&1; then
      return 0
    fi
    sleep 2
  done
  return 1
}

# Vectorization runs in a background thread of the api process, so recreating
# the api stops an unfinished run. Saved batches stay in the database; this
# starts it again (it continues with movies that have no vector yet). When all
# movies are vectorized it does nothing. Best effort, like the warm-up.
resume_vectorization() {
  local api_key="$1" status
  status="$(curl -fsS --max-time 10 -H "X-API-Key: $api_key" \
    http://127.0.0.1:8000/movies-vectors/status)" || {
    echo "!! could not read the vectorization status (not fatal)" >&2
    return 0
  }
  if python3 -c 'import json, sys; s = json.load(sys.stdin); sys.exit(0 if s["vectorizedMovies"] < s["totalMovies"] else 1)' <<<"$status"; then
    echo "==> resuming vectorization: $status"
    curl -fsS --max-time 10 -o /dev/null -X POST -H "X-API-Key: $api_key" \
      http://127.0.0.1:8000/update-movies-vectors \
      || echo "!! could not resume vectorization (not fatal)" >&2
  fi
}

export APP_IMAGE="$NEW_IMAGE"
echo "==> pull $APP_IMAGE"
docker compose pull --quiet

echo "==> database"
docker compose up -d --wait db

echo "==> migrations"
docker compose run --rm migrate

echo "==> api"
docker compose up -d --no-deps api

if wait_healthy; then
  echo "==> bot, worker"
  docker compose up -d --no-deps bot worker
  echo "$NEW_IMAGE" > "$STATE_FILE"
  echo "==> deployed $NEW_IMAGE"
  # Manual commands (`docker compose run ...` without APP_IMAGE) use the local
  # :latest tag; point it at the deployed image, or they run a stale one.
  docker tag "$NEW_IMAGE" "${NEW_IMAGE%@*}:latest"
  # Images are pulled by digest, so old ones stay referenced and a plain
  # `prune` never removes them. Remove every image no container uses; a
  # rollback pulls its image again by digest.
  docker image prune -af >/dev/null
  # Warm up: the embedding model is loaded lazily (and downloaded on the very
  # first run), so one search now keeps the first user request fast.
  # Best effort: a failed warm-up does not fail the deploy.
  api_key="$(sed -n 's/^API_KEY=//p' .env)"
  echo "==> warming up the embedding model"
  curl -fsS --max-time 600 -o /dev/null -H "X-API-Key: $api_key" \
    'http://127.0.0.1:8000/movies/search?q=warm%20up&limit=1' \
    && echo "==> warm" || echo "!! warm-up failed (not fatal)" >&2
  resume_vectorization "$api_key"
  exit 0
fi

echo "!! new api is not healthy" >&2
docker compose logs --tail 100 api >&2 || true

if [[ -n "$previous_image" ]]; then
  echo "==> rolling back to $previous_image" >&2
  APP_IMAGE="$previous_image" docker compose up -d --no-deps api
  if wait_healthy; then
    APP_IMAGE="$previous_image" docker compose up -d --no-deps bot worker
    echo "==> rolled back" >&2
  else
    echo "!! rollback is not healthy either" >&2
  fi
fi
exit 1
