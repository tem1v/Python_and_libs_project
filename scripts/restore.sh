#!/usr/bin/env bash
# Восстановление PostgreSQL из копии.
#   scripts/restore.sh                         — самая свежая копия из backups/, со вопросом
#   scripts/restore.sh backups/файл.sql.gz     — конкретная копия
#   добавьте -y, чтобы не спрашивать подтверждение
# ТЕКУЩИЕ ДАННЫЕ БД БУДУТ ЗАМЕНЕНЫ.
set -euo pipefail
cd "$(dirname "$0")/.."
if [ -f .env ]; then set -a; . ./.env; set +a; fi
DB="${POSTGRES_DB:-buildprice}"
DB_USER="${POSTGRES_USER:-buildprice}"

FILE=""
YES=0
for arg in "$@"; do
  if [ "$arg" = "-y" ]; then YES=1; else FILE="$arg"; fi
done
if [ -z "$FILE" ]; then
  FILE="$(ls -1t backups/buildprice_*.sql.gz 2>/dev/null | head -1 || true)"
fi
if [ -z "$FILE" ] || [ ! -f "$FILE" ]; then
  echo "Копия не найдена: ${FILE:-в папке backups/ нет файлов}" >&2
  exit 1
fi

if [ "$YES" -ne 1 ]; then
  read -r -p "Заменить данные БД '$DB' копией $FILE? [y/N] " answer
  case "$answer" in y|Y|д|Д) ;; *) echo "Отменено"; exit 1 ;; esac
fi

# автосбор не должен писать в БД во время восстановления
docker compose stop scheduler >/dev/null 2>&1 || true
gzip -dc "$FILE" | docker compose exec -T db psql -q -v ON_ERROR_STOP=1 -U "$DB_USER" -d "$DB" >/dev/null
docker compose exec -T web python manage.py migrate --noinput >/dev/null
docker compose start scheduler >/dev/null 2>&1 || true
echo "Восстановлено из $FILE"
