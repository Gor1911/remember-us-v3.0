#!/bin/bash
# Daily backup of PostgreSQL and uploaded media — run from cron (installed by bootstrap.sh).
# With .env.backup in place it also uploads an encrypted copy off the server (offsite-backup.sh).
# Restore DB:    gunzip -c db-<ts>.sql.gz | docker compose --env-file .env.prod exec -T db sh -c 'psql -U "$POSTGRES_USER" "$POSTGRES_DB"'
# Restore media: docker compose --env-file .env.prod exec -T backend tar xzf - -C /app < media-<ts>.tar.gz
set -euo pipefail
umask 077  # the dumps hold personal data

cd "$(dirname "$0")"

DC="docker compose --env-file .env.prod"
BACKUP_DIR="/opt/remember-us/backups"
KEEP_DAYS=7
TS="$(date +%Y%m%d-%H%M%S)"

mkdir -p "$BACKUP_DIR/offsite"
chmod 700 "$BACKUP_DIR"

exec 9> "$BACKUP_DIR/.lock"
flock -n 9 || { echo "[!] Another backup is still running" >&2; exit 1; }

# Under a temporary name first: an interrupted backup must not look like a good one.
$DC exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB"' | gzip > "$BACKUP_DIR/db.partial"
mv "$BACKUP_DIR/db.partial" "$BACKUP_DIR/db-$TS.sql.gz"
$DC exec -T backend tar czf - -C /app mediafiles > "$BACKUP_DIR/media.partial"
mv "$BACKUP_DIR/media.partial" "$BACKUP_DIR/media-$TS.tar.gz"

find "$BACKUP_DIR" -maxdepth 1 \( -name 'db-*.sql.gz' -o -name 'media-*.tar.gz' \) -mtime +"$KEEP_DAYS" -delete

echo "Backup $TS done: $(du -sh "$BACKUP_DIR" | cut -f1) total in $BACKUP_DIR"

# Erase what was deleted more than 30 days ago, right after a fresh copy exists. Off until somebody has
# read the output of `purge_deleted --dry-run` and set PURGE_DELETED=true in .env.prod.
if grep -q '^PURGE_DELETED=true' .env.prod; then
    $DC exec -T backend python manage.py purge_deleted || echo "[!] purge_deleted failed" >&2
fi

if [ -f .env.backup ]; then
    cp "$BACKUP_DIR/db-$TS.sql.gz" "$BACKUP_DIR/offsite/db.sql.gz"
    bash offsite-backup.sh push
fi
