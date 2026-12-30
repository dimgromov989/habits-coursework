#!/usr/bin/env bash
set -euo pipefail

docker compose config --quiet
docker compose up -d --wait --wait-timeout 120 db redis
docker build --target test -t habits-web:test .
APP_TAG=test docker compose run --rm --no-deps web sh -ec '
    python -m pycodestyle accounts habits notifications config manage.py
    python manage.py check
    python manage.py makemigrations --check --dry-run
    python manage.py spectacular --validate --fail-on-warn --file /tmp/schema.yaml
    python -m coverage run manage.py test
    python -m coverage report
'
