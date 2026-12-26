#!/bin/bash
# Encrypted off-server backups (restic, any S3-compatible storage). Settings: .env.backup, see README.
#
#   bash offsite-backup.sh init            create the encrypted repository (once)
#   bash offsite-backup.sh push            upload the latest dump and the media (backup.sh runs it daily)
#   bash offsite-backup.sh restore-test    restore the latest copy into throwaway containers and verify it
#   bash offsite-backup.sh restore <dir>   download and decrypt the latest copy into an empty directory
#   bash offsite-backup.sh restic <args>   any other restic command, e.g. "restic snapshots"
set -euo pipefail

cd "$(dirname "$0")"

DC="docker compose --env-file .env.prod"
STAGING="/opt/remember-us/backups/offsite"
RESTIC_IMAGE="restic/restic:0.18.0"
# Everything older is erased, so data that users delete leaves the backups within about two months.
KEEP=(--keep-daily 14 --keep-weekly 8)
SNAPSHOT=(--host empire-of-legacy --tag daily)

die() { echo "[!] $*" >&2; exit 1; }

[ -f .env.backup ] || die "infra/.env.backup is missing, copy it from .env.backup.example"

setting() { sed -n "s/^$1=//p" .env.backup | tail -n 1 | tr -d '\r'; }

for name in RESTIC_REPOSITORY RESTIC_PASSWORD; do
    case "$(setting "$name")" in ""|*CHANGE_ME*) die "$name is not set in .env.backup" ;; esac
done

# Usage: run_restic [docker options] -- <restic arguments>
run_restic() {
    local options=()
    while [ "$1" != "--" ]; do options+=("$1"); shift; done
    shift
    docker run --rm --env-file .env.backup -e GOMAXPROCS=1 --memory 768m \
        -v empire-restic-cache:/root/.cache/restic ${options[@]+"${options[@]}"} "$RESTIC_IMAGE" "$@"
}

# A monitoring service (e.g. healthchecks.io) alerts when this ping stops coming.
ping_ok() {
    local url
    url="$(setting "$1")"
    [ -z "$url" ] || curl -fsS -m 15 --retry 3 -o /dev/null "$url" || echo "[!] $1 did not answer" >&2
}

push() {
    [ -s "$STAGING/db.sql.gz" ] || die "No dump in $STAGING, run backup.sh"
    local backend
    backend="$($DC ps -q backend)"
    [ -n "$backend" ] || die "The backend container is not running (its media volume is backed up)"
    run_restic -- unlock  # removes only stale locks, left by an interrupted run
    run_restic --volumes-from "$backend:ro" -v "$STAGING:/staging:ro" -- \
        backup "${SNAPSHOT[@]}" /staging /app/mediafiles
    run_restic -- forget --host empire-of-legacy --tag daily "${KEEP[@]}" --prune
    # Structure of the whole repository, plus a random part of the stored data itself.
    run_restic -- check --read-data-subset=5%
    ping_ok BACKUP_PING_URL
    echo "Off-server backup done"
}

restore() {
    local target="${1:-}"
    [ -n "$target" ] || die "Usage: offsite-backup.sh restore <empty directory>"
    mkdir -p "$target"
    [ -z "$(ls -A "$target")" ] || die "$target is not empty"
    target="$(cd "$target" && pwd)"
    chmod 700 "$target"
    run_restic -v "$target:/restore" -- restore latest "${SNAPSHOT[@]}" --target /restore
    echo "Restored into $target: staging/db.sql.gz and app/mediafiles"
}

restore_test() {
    local name="empire-restore-test-$$" image user db missing lost users pages
    image="$(docker inspect -f '{{.Config.Image}}' "$($DC ps -q db)")"
    user="$($DC exec -T db printenv POSTGRES_USER)"
    db="$($DC exec -T db printenv POSTGRES_DB)"
    # shellcheck disable=SC2064  # expand the name now
    trap "docker rm -fv $name > /dev/null 2>&1 || true; docker volume rm $name > /dev/null 2>&1 || true" EXIT

    docker volume create "$name" > /dev/null
    run_restic -v "$name:/restore" -- restore latest "${SNAPSHOT[@]}" --target /restore

    # Same PostgreSQL image as production, no network, removed at the end.
    docker run -d --name "$name" --network none --memory 512m -v "$name:/restore:ro" \
        -e POSTGRES_USER="$user" -e POSTGRES_DB="$db" -e POSTGRES_HOST_AUTH_METHOD=trust "$image" > /dev/null
    in_test() { docker exec -i "$name" "$@"; }
    query() { in_test psql -U "$user" -d "$db" -v ON_ERROR_STOP=1 -At -c "$1" < /dev/null; }

    # Over TCP: the temporary server of the image's first start listens only on the socket.
    local ready=""
    for _ in $(seq 1 60); do
        if in_test pg_isready -q -h 127.0.0.1 -U "$user" < /dev/null; then ready=1; break; fi
        sleep 1
    done
    [ -n "$ready" ] || die "The test database did not start"

    [ -n "$(in_test find /restore/staging/db.sql.gz -mtime -2 < /dev/null)" ] \
        || die "The latest copy is older than two days"
    # shellcheck disable=SC2016
    in_test sh -c 'set -o pipefail; gunzip -c /restore/staging/db.sql.gz | psql -q -v ON_ERROR_STOP=1 -U "$0" -d "$1" > /dev/null' \
        "$user" "$db" < /dev/null || die "The database dump does not load"
    users="$(query 'SELECT count(*) FROM users_user')"
    pages="$(query 'SELECT count(*) FROM pages_memorialpage')"
    [ "$users" -gt 0 ] || die "The restored database has no users"

    # Every file the database knows must be in the copy. A file that is gone from the live site
    # as well is not a backup problem.
    # shellcheck disable=SC2016
    missing="$(query "SELECT file FROM media_mediafile WHERE file <> '' UNION SELECT image FROM qr_qrcode WHERE image <> ''" \
        | in_test sh -c 'while IFS= read -r f; do [ -s "/restore/app/mediafiles/$f" ] || printf "%s\n" "$f"; done')"
    # shellcheck disable=SC2016
    lost="$(printf '%s' "$missing" \
        | $DC exec -T backend sh -c 'while IFS= read -r f || [ -n "$f" ]; do [ -s "/app/mediafiles/$f" ] && echo x; done; true' | wc -l)"
    [ "$lost" -eq 0 ] || die "$lost media files are on the site but not in the copy"
    [ -z "$missing" ] || echo "Note: $(printf '%s\n' "$missing" | wc -l) files are missing on the live site too"

    ping_ok RESTORE_TEST_PING_URL
    echo "Restore test passed: $users users, $pages memorials, media files checked"
}

case "${1:-}" in
    init) run_restic -- init ;;
    push) push ;;
    restore) restore "${2:-}" ;;
    restore-test) restore_test ;;
    restic) shift; run_restic -- "$@" ;;
    *) sed -n '2,8p' "$0" | sed 's/^# \{0,1\}//'; exit 1 ;;
esac
