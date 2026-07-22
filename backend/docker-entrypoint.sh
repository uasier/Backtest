#!/usr/bin/env sh
set -eu

APP_DATA_DIR="${APP_DATA_DIR:-/app/data}"
APP_LOG_DIR="${APP_LOG_DIR:-/app/logs}"
mkdir -p "$APP_DATA_DIR" "$APP_LOG_DIR"

case "${RUN_MIGRATIONS:-0}" in
  1)
    python manage.py makemigrations --check --dry-run
    python manage.py migrate --noinput
    ;;
  0)
    python manage.py migrate --check
    python manage.py makemigrations --check --dry-run
    ;;
  *)
    echo "RUN_MIGRATIONS 仅允许设置为 0 或 1" >&2
    exit 2
    ;;
esac

exec "$@"
