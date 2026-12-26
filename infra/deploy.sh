#!/bin/bash
# Release script for Empire of Legacy — runs on the VPS.
# Called by CI after images are pushed to GHCR; also usable by hand for rollback:
#   cd /opt/remember-us/infra && bash deploy.sh <commit-sha>
set -euo pipefail
umask 077  # the dumps and .env files hold personal data and passwords

cd "$(dirname "$0")"

export IMAGE_TAG="${1:-latest}"
DC="docker compose --env-file .env.prod"
BACKUP_DIR="/opt/remember-us/backups"

if [ ! -f .env.prod ]; then
    echo "[!] infra/.env.prod is missing — run bootstrap.sh first." >&2
    exit 1
fi

# Settings this release needs: checked before anything is touched.
setting() { sed -n "s/^$1=//p" .env.prod | tail -n 1 | tr -d '\r'; }
problems=""
redis_password="$(setting REDIS_PASSWORD)"
case "$redis_password" in
    ""|*CHANGE_ME*|*[!A-Za-z0-9]*) problems+="  REDIS_PASSWORD: set it to letters and digits (openssl rand -hex 32)"$'\n' ;;
    *) for name in REDIS_URL CELERY_BROKER_URL CELERY_RESULT_BACKEND; do
           case "$(setting "$name")" in
               "redis://:$redis_password@redis:6379/"*) ;;
               *) problems+="  $name: must be redis://:<REDIS_PASSWORD>@redis:6379/<number>"$'\n' ;;
           esac
       done ;;
esac
if [ "$(setting PUBLIC_SCHEME)" = "https" ] && [ "$(setting HTTPS_ENABLED | tr 'A-Z' 'a-z')" = "false" ]; then
    problems+="  HTTPS_ENABLED: must be true on an https site"$'\n'
fi
if [ -n "$problems" ]; then
    printf '[!] Nothing was changed. Fix infra/.env.prod first:\n%s' "$problems" >&2
    exit 1
fi

# Private preview (basic auth). PREVIEW_AUTH=user:password in .env.prod closes the site; empty opens it.
# .htpasswd is rewritten on every deploy, so the password lives in one place.
PREVIEW_AUTH="$(sed -n 's/^PREVIEW_AUTH=//p' .env.prod | tail -n 1 | tr -d '\r')"
PREVIEW_AUTH="${PREVIEW_AUTH%\"}"; PREVIEW_AUTH="${PREVIEW_AUTH#\"}"
# If the file was ever missing, docker created an empty directory in its place.
[ -d .htpasswd ] && rmdir .htpasswd
if [ -n "$PREVIEW_AUTH" ]; then
    preview_user="${PREVIEW_AUTH%%:*}"
    preview_pass="${PREVIEW_AUTH#*:}"
    if [ "$preview_user" = "$PREVIEW_AUTH" ] || [ -z "$preview_user" ] || [ -z "$preview_pass" ]; then
        echo "[!] PREVIEW_AUTH in .env.prod must look like user:password" >&2
        exit 1
    fi
    command -v openssl > /dev/null || { echo "[!] openssl is required for PREVIEW_AUTH" >&2; exit 1; }
    # Written in place (not mv) so the file bind-mounted into nginx keeps its inode.
    printf '%s:%s\n' "$preview_user" "$(printf '%s' "$preview_pass" | openssl passwd -apr1 -stdin)" > .htpasswd
    chmod 644 .htpasswd  # read by the nginx worker user inside the container
    export NGINX_AUTH_BASIC="Empire of Legacy preview"
    echo "==> Private preview: site closed with basic auth (user: $preview_user)"
else
    [ -f .htpasswd ] || : > .htpasswd
    export NGINX_AUTH_BASIC="off"
    echo "==> Private preview off: site is open"
fi

echo "==> Deploying image tag: $IMAGE_TAG"

mkdir -p "$BACKUP_DIR"
chmod 700 "$BACKUP_DIR"
if [ -n "$($DC ps --status running -q db)" ]; then
    echo "==> Pre-deploy database backup..."
    $DC exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB"' \
        | gzip > "$BACKUP_DIR/pre-deploy-$(date +%Y%m%d-%H%M%S)-${IMAGE_TAG:0:7}.sql.gz"
    # Keep the 10 most recent pre-deploy dumps
    ls -1t "$BACKUP_DIR"/pre-deploy-*.sql.gz 2>/dev/null | tail -n +11 | xargs -r rm -f
else
    echo "==> Database not running yet (first deploy) — skipping backup."
fi

echo "==> Pulling images..."
$DC pull backend celery frontend

# The backend image runs as the unprivileged user "app" (uid 10001, backend/Dockerfile). The volumes it
# writes to must belong to it; chowning on every deploy also fixes files that root wrote by hand.
echo "==> Volume ownership (uid 10001)..."
$DC run --rm --no-deps -T --user root --entrypoint chown backend -R 10001:10001 /app/mediafiles /app/staticfiles

echo "==> Applying migrations..."
$DC run --rm backend python manage.py migrate --noinput

echo "==> Starting containers..."
$DC up -d --no-build --remove-orphans

# Recreate nginx on every deploy (about a second of downtime):
# - its config is a template that the image renders into conf.d only when the container starts,
#   so neither `nginx -s reload` nor an unchanged compose file would apply a new nginx.conf;
# - a recreated bind mount also follows nginx.conf if the copy replaced the file (new inode);
# - it resolves the backend/frontend upstreams again: the recreated containers may have new IPs
#   on the docker network, and a running nginx would keep proxying to the old ones (502).
echo "==> Recreating nginx..."
$DC up -d --no-build --no-deps --force-recreate nginx

echo "==> Smoke check..."
CURL_AUTH=()
[ -n "$PREVIEW_AUTH" ] && CURL_AUTH=(-u "$PREVIEW_AUTH")
# With PUBLIC_SCHEME=https, port 80 only redirects: check the site through the host's :443
# (the same path browsers take) and pin the domain to this machine.
PUBLIC_HOST="$(sed -n 's/^PUBLIC_HOST=//p' .env.prod | tail -n 1 | tr -d '\r"')"
PUBLIC_SCHEME="$(sed -n 's/^PUBLIC_SCHEME=//p' .env.prod | tail -n 1 | tr -d '\r"')"
if [ "$PUBLIC_SCHEME" = "https" ] && [ -n "$PUBLIC_HOST" ]; then
    BASE_URL="https://$PUBLIC_HOST"
    CURL_AUTH+=(--resolve "$PUBLIC_HOST:443:127.0.0.1")
    # Retried: nginx was just recreated and may still be starting.
    code=""
    for _ in $(seq 1 30); do
        code="$(curl -s -o /dev/null -w '%{http_code}' http://localhost/ || true)"
        [ "$code" = "301" ] && break
        sleep 2
    done
    if [ "$code" != "301" ]; then
        echo "[!] http://localhost/ answered $code (expected a 301 to https)" >&2
        exit 1
    fi
    echo "    OK  http redirects to https (301)"
else
    BASE_URL="http://localhost"
fi
for url in "$BASE_URL/" "$BASE_URL/admin/login/"; do
    ok=""
    for _ in $(seq 1 30); do
        if curl -fsS -o /dev/null ${CURL_AUTH[@]+"${CURL_AUTH[@]}"} "$url"; then ok=1; break; fi
        sleep 2
    done
    if [ -z "$ok" ]; then
        echo "[!] $url did not respond with 2xx within 60s" >&2
        $DC ps
        $DC logs --tail 50 backend frontend nginx
        exit 1
    fi
    echo "    OK  $url"
done

if [ -n "$PREVIEW_AUTH" ]; then
    resolve=()
    [ "$BASE_URL" != "http://localhost" ] && resolve=(--resolve "$PUBLIC_HOST:443:127.0.0.1")
    code="$(curl -s -o /dev/null -w '%{http_code}' ${resolve[@]+"${resolve[@]}"} "$BASE_URL/")"
    if [ "$code" != "401" ]; then
        echo "[!] Private preview is on, but / answered $code without a password (expected 401)" >&2
        exit 1
    fi
    echo "    OK  / is closed without a password (401)"
fi

docker image prune -f > /dev/null

echo "==> Deploy of $IMAGE_TAG complete."
