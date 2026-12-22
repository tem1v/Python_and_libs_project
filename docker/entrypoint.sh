#!/bin/sh
set -e

# Wait for PostgreSQL when DATABASE_URL points to it
if [ -n "$DATABASE_URL" ] && [ -n "$DB_HOST" ]; then
  echo "Waiting for database at $DB_HOST:${DB_PORT:-5432}..."
  until nc -z "$DB_HOST" "${DB_PORT:-5432}"; do sleep 1; done
fi

# Only the web container prepares the DB; the scheduler sets RUN_MIGRATIONS=0
if [ "${RUN_MIGRATIONS:-1}" = "1" ]; then
  python manage.py migrate --noinput
fi

if [ "${RUN_MIGRATIONS:-1}" = "1" ] && [ -n "$DJANGO_SUPERUSER_USERNAME" ] && [ -n "$DJANGO_SUPERUSER_PASSWORD" ]; then
  python manage.py createsuperuser --noinput 2>/dev/null || true
fi

if [ "${RUN_MIGRATIONS:-1}" = "1" ] && [ "$SEED_DEMO" = "1" ]; then
  python manage.py seed_demo
fi

exec "$@"
