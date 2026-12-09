#!/bin/sh
set -e

# Wait for PostgreSQL when DATABASE_URL points to it
if [ -n "$DATABASE_URL" ] && [ -n "$DB_HOST" ]; then
  echo "Waiting for database at $DB_HOST:${DB_PORT:-5432}..."
  until nc -z "$DB_HOST" "${DB_PORT:-5432}"; do sleep 1; done
fi

python manage.py migrate --noinput

if [ -n "$DJANGO_SUPERUSER_USERNAME" ] && [ -n "$DJANGO_SUPERUSER_PASSWORD" ]; then
  python manage.py createsuperuser --noinput 2>/dev/null || true
fi

if [ "$SEED_DEMO" = "1" ]; then
  python manage.py seed_demo
fi

exec "$@"
