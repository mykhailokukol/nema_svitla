#!/bin/sh
# Production deploy. Runs on the server: invoked by CI over SSH (as the deploy key's
# forced command), or manually: /opt/nema_svitla/scripts/deploy.sh
set -eu
cd "$(dirname "$0")/.."

git pull --ff-only --quiet
docker compose -f docker-compose.yml up -d --build --remove-orphans
docker image prune -f > /dev/null
docker compose -f docker-compose.yml ps
