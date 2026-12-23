#!/usr/bin/env bash
# Резервная копия PostgreSQL из docker compose в backups/buildprice_YYYY-MM-DD_HH-MM-SS.sql.gz
# Использование: scripts/backup.sh [папка]   (по умолчанию ./backups, хранятся последние BACKUP_KEEP=14 копий)
set -euo pipefail
cd "$(dirname "$0")/.."
if [ -f .env ]; then set -a; . ./.env; set +a; fi
DB="${POSTGRES_DB:-buildprice}"
DB_USER="${POSTGRES_USER:-buildprice}"
DIR="${1:-backups}"
KEEP="${BACKUP_KEEP:-14}"
mkdir -p "$DIR"
FILE="$DIR/buildprice_$(date +%Y-%m-%d_%H-%M-%S).sql.gz"
TMP="$FILE.tmp"

docker compose exec -T db pg_dump -U "$DB_USER" -d "$DB" --clean --if-exists --no-owner | gzip > "$TMP"
# пустой дамп = ошибка (например, контейнер db не запущен)
if [ "$(gzip -dc "$TMP" | head -c 100 | wc -c)" -lt 100 ]; then
  rm -f -- "$TMP"
  echo "Ошибка: пустой дамп. Запущен ли контейнер db?" >&2
  exit 1
fi
mv -- "$TMP" "$FILE"
echo "Готово: $FILE ($(du -h "$FILE" | cut -f1))"

# ротация: оставляем последние $KEEP копий в этой папке
ls -1t -- "$DIR"/buildprice_*.sql.gz 2>/dev/null | tail -n +"$((KEEP + 1))" | while read -r old; do
  rm -f -- "$old"
  echo "Удалена старая копия: $old"
done
