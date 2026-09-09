#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export DOCKER_API_VERSION=1.41
docker compose -f docker-compose.yml -f docker-compose.prod.yml build
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d
docker compose -f docker-compose.yml -f docker-compose.prod.yml exec -T web python manage.py migrate --noinput
docker compose -f docker-compose.yml -f docker-compose.prod.yml restart web
docker compose -f docker-compose.yml -f docker-compose.prod.yml ps
