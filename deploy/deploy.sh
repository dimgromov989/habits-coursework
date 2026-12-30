#!/usr/bin/env bash
set -euo pipefail

: "${DEPLOY_HOST:?Missing DEPLOY_HOST}" "${DEPLOY_USER:?Missing DEPLOY_USER}"
: "${DEPLOY_SSH_KEY:?Missing DEPLOY_SSH_KEY}" "${DEPLOY_KNOWN_HOSTS:?Missing DEPLOY_KNOWN_HOSTS}"
[[ $APP_TAG =~ ^[0-9a-f]{40}$ ]]
[[ $DEPLOY_HOST =~ ^[a-zA-Z0-9][a-zA-Z0-9.-]*$ ]]
[[ $DEPLOY_USER =~ ^[a-z_][a-z0-9_-]*$ ]]

umask 077
keys=$(mktemp -d)
trap 'rm -f "$keys/id" "$keys/known_hosts"; rmdir "$keys"' EXIT
printf '%s\n' "$DEPLOY_SSH_KEY" | tr -d '\r' > "$keys/id"
printf '%s\n' "$DEPLOY_KNOWN_HOSTS" > "$keys/known_hosts"
unset DEPLOY_SSH_KEY

remote() {
    ssh -i "$keys/id" -o BatchMode=yes -o IdentitiesOnly=yes \
        -o ConnectTimeout=15 -o StrictHostKeyChecking=yes \
        -o UserKnownHostsFile="$keys/known_hosts" "$DEPLOY_USER@$DEPLOY_HOST" "$@"
}

docker save "habits-web:$APP_TAG" | gzip -1 | remote 'docker load'
tar -czf - docker-compose.yml deploy/nginx.conf |
    remote 'mkdir -p ~/habits && tar -xzf - -C ~/habits'

remote "bash -se -- $APP_TAG $DEPLOY_HOST" <<'REMOTE'
set -euo pipefail
cd ~/habits
umask 077
if [[ ! -e .env ]]; then
    secret=$(openssl rand -hex 48)
    password=$(openssl rand -hex 32)
    cat > .env <<ENV
DJANGO_SECRET_KEY=$secret
POSTGRES_PASSWORD=$password
DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1,$2
DJANGO_DEBUG=0
HTTP_BIND=0.0.0.0
HTTP_PORT=80
ENV
fi
grep -Eq '^DJANGO_SECRET_KEY=.{50,}$' .env
grep -Eq '^POSTGRES_PASSWORD=.{24,}$' .env
grep -qx 'DJANGO_DEBUG=0' .env
sed -i '/^APP_TAG=/d' .env
printf 'APP_TAG=%s\n' "$1" >> .env
docker compose up -d --no-build --wait --wait-timeout 180
docker compose exec -T nginx wget -qO /dev/null http://127.0.0.1/static/admin/css/base.css
docker compose ps
REMOTE

curl -fsS --retry 5 --retry-connrefused --max-time 10 \
    "http://$DEPLOY_HOST/api/habits/public/" | jq -e '.results | type == "array"'
