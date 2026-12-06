#!/usr/bin/env bash

set -e

DATA_DIR="${DATA_DIR:-/usr/src/app/data}"

python manage.py migrate --noinput
python manage.py createcachetable

# The search index is a table of the database, kept up to date as pages are saved: the migration
# builds it. FORCE_REINDEX=1 rebuilds it at the start.
if [ "$FORCE_REINDEX" = "1" ]; then
  python manage.py rebuild_index --noinput || true
fi

# Quiet on success; errors are still printed.
python manage.py collectstatic --noinput --verbosity 0 || true
python manage.py compilemessages --verbosity 0 || true

# Compress in advance what the gateway sends as text (gzip_static): not redone for every request.
find staticfiles -type f \( -name '*.js' -o -name '*.css' -o -name '*.svg' -o -name '*.json' \) \
  -exec gzip -kf9 {} + 2>/dev/null || true

# Sets the instance up from ADMIN_* when given, else prints how to open the setup screen.
python manage.py bootstrap_instance

if [ "$DJANGO_SETTINGS_MODULE" = "quillkeep.settings.prod" ]; then
  # Workers, threads, keep-alive...: see gunicorn.conf.py (WEB_CONCURRENCY, WEB_THREADS).
  exec gunicorn -c gunicorn.conf.py quillkeep.wsgi:application
else
  exec python manage.py runserver 0.0.0.0:8000
fi
