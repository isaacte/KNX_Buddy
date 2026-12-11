#!/bin/sh
# Arranque: migraciones, catálogo inicial (idempotente) y superusuario opcional.
set -e

python manage.py migrate --noinput
python manage.py seed_knx_catalog

if [ -n "$DJANGO_SUPERUSER_USERNAME" ] && [ -n "$DJANGO_SUPERUSER_PASSWORD" ]; then
  python manage.py createsuperuser --noinput 2>/dev/null || true
fi

exec "$@"
