#!/usr/bin/env bash
# Render build command for the EBSE API:  ./build.sh   (Root Directory: backend)
# Start command:                          gunicorn config.wsgi:application
#
# Fails the deploy on any error. Migrations only add/alter schema as committed in the repo.
# Categories are NOT seeded here; run `python manage.py seed_categories` deliberately.
set -o errexit

pip install -r requirements.txt
python manage.py collectstatic --noinput
python manage.py migrate --noinput
# Reported in the deploy log, but never blocks a deploy.
python manage.py check_media_storage || echo "WARNING: photo uploads are not working, see the message above."
