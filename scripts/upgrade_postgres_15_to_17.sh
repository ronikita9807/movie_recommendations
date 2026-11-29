#!/usr/bin/env bash
# Move the local docker-compose database from PostgreSQL 15 to 17.
#
# PostgreSQL data directories are not compatible across major versions, so the
# data is copied with pg_dump/pg_restore:
#   <project>_postgres_data       (PG 15, old)  -- left untouched, acts as a backup
#   <project>_postgres_data_pg17  (PG 17, new)  -- created and filled by this script
#
# Usage (from the repository root, with the compose stack stopped):
#   scripts/upgrade_postgres_15_to_17.sh
# Env: COMPOSE_PROJECT_NAME (default: name of the current directory)
set -euo pipefail

PROJECT="${COMPOSE_PROJECT_NAME:-$(basename "$PWD")}"
OLD_VOLUME="${PROJECT}_postgres_data"
OLD_IMAGE="pgvector/pgvector:pg15"
DB=pet_project_db
DB_USER=postgres
TMP_CONTAINER="${PROJECT}-pg15-dump"
DUMP_FILE="$(mktemp -d)/${DB}.dump"
COMPOSE=(docker compose -p "$PROJECT")

log() { printf '\n==> %s\n' "$*"; }
cleanup() { docker rm -f "$TMP_CONTAINER" >/dev/null 2>&1 || true; }
trap cleanup EXIT

wait_ready() {  # container
  for _ in $(seq 1 60); do
    docker exec "$1" pg_isready -U "$DB_USER" -d "$DB" >/dev/null 2>&1 && return 0
    sleep 1
  done
  echo "PostgreSQL in $1 did not become ready" >&2
  return 1
}

row_counts() {  # container -> "table count" lines
  docker exec "$1" psql -U "$DB_USER" -d "$DB" -tA -F' ' -c "
    SELECT format('SELECT %L, count(*) FROM %I', tablename, tablename)
    FROM pg_tables WHERE schemaname = 'public' ORDER BY tablename" \
  | while read -r query; do
      docker exec "$1" psql -U "$DB_USER" -d "$DB" -tA -F' ' -c "$query"
    done
}

if ! docker volume inspect "$OLD_VOLUME" >/dev/null 2>&1; then
  echo "Volume $OLD_VOLUME not found: nothing to migrate." >&2
  exit 1
fi
if [ -n "$("${COMPOSE[@]}" ps -q 2>/dev/null)" ]; then
  echo "Stop the stack first: docker compose -p $PROJECT down (without -v)" >&2
  exit 1
fi

log "Starting a temporary PostgreSQL 15 on $OLD_VOLUME"
docker run -d --name "$TMP_CONTAINER" -v "$OLD_VOLUME":/var/lib/postgresql/data \
  -e POSTGRES_PASSWORD=unused "$OLD_IMAGE" >/dev/null
wait_ready "$TMP_CONTAINER"
OLD_COUNTS="$(row_counts "$TMP_CONTAINER")"

log "Dumping $DB"
docker exec "$TMP_CONTAINER" pg_dump -U "$DB_USER" -d "$DB" -Fc > "$DUMP_FILE"
echo "dump: $(du -h "$DUMP_FILE" | cut -f1)"
cleanup

log "Starting PostgreSQL 17 (new volume)"
"${COMPOSE[@]}" up -d --wait --quiet-pull db
NEW_CONTAINER="$("${COMPOSE[@]}" ps -q db)"
wait_ready "$NEW_CONTAINER"
if [ "$(docker exec "$NEW_CONTAINER" psql -U "$DB_USER" -d "$DB" -tAc \
      "SELECT count(*) FROM pg_tables WHERE schemaname = 'public'")" != "0" ]; then
  echo "The PostgreSQL 17 database is not empty; refusing to restore over it." >&2
  exit 1
fi

log "Restoring into PostgreSQL 17"
docker exec -i "$NEW_CONTAINER" pg_restore -U "$DB_USER" -d "$DB" --no-owner --exit-on-error \
  < "$DUMP_FILE"
docker exec "$NEW_CONTAINER" psql -U "$DB_USER" -d "$DB" -qc "ANALYZE"
NEW_COUNTS="$(row_counts "$NEW_CONTAINER")"

log "Row counts (PG15 -> PG17)"
paste -d' ' <(echo "$OLD_COUNTS") <(echo "$NEW_COUNTS" | cut -d' ' -f2) | column -t
if [ "$OLD_COUNTS" != "$NEW_COUNTS" ]; then
  echo "Row counts differ!" >&2
  exit 1
fi

log "Done. Old volume $OLD_VOLUME is kept as a backup; remove it when you are sure:"
echo "  docker volume rm $OLD_VOLUME"
rm -f "$DUMP_FILE"
