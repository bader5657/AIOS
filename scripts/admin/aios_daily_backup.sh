#!/usr/bin/env bash
# Daily AIOS backup: PostgreSQL dump, business originals/manifests and
# runtime and database configuration, kept for AIOS_BACKUP_KEEP_DAYS days.
# Runs as root from aios-backup.service. Prints no secrets.
set -euo pipefail
umask 077

BACKUP_ROOT="${AIOS_BACKUP_ROOT:-/opt/aios/backups/daily}"
DOCUMENT_ROOT="${AIOS_BACKUP_DOCUMENT_ROOT:-/opt/aios/data/documents}"
RUNTIME_ENV="${AIOS_BACKUP_RUNTIME_ENV:-/opt/aios/runtime/config/runtime.env}"
POSTGRES_ENV="${AIOS_BACKUP_POSTGRES_ENV:-/opt/aios/docker/postgres/.env}"
CONTAINER="${AIOS_BACKUP_CONTAINER:-aios-postgres}"
KEEP_DAYS="${AIOS_BACKUP_KEEP_DAYS:-14}"
DOCKER="${AIOS_BACKUP_DOCKER:-docker}"

[[ "$KEEP_DAYS" =~ ^[1-9][0-9]{0,2}$ ]] || { echo "invalid AIOS_BACKUP_KEEP_DAYS" >&2; exit 2; }

STAMP="$(date +%Y%m%d-%H%M%S)"
TARGET="$BACKUP_ROOT/$STAMP"
PARTIAL="$BACKUP_ROOT/.partial-$STAMP"
mkdir -p "$BACKUP_ROOT"
chmod 700 "$BACKUP_ROOT"
trap 'rm -rf "$PARTIAL"' EXIT
mkdir "$PARTIAL"

# 1. Database (custom format, restorable with pg_restore). Credentials stay
#    inside the container; nothing is passed on the command line.
"$DOCKER" exec "$CONTAINER" sh -c \
    'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > "$PARTIAL/aios-db.dump"
"$DOCKER" exec "$CONTAINER" sh -c \
    'pg_dumpall -U "$POSTGRES_USER" --globals-only' > "$PARTIAL/aios-roles.sql"
# A dump that pg_restore cannot list is treated as a failed backup.
"$DOCKER" exec -i "$CONTAINER" pg_restore --list < "$PARTIAL/aios-db.dump" > /dev/null

# 2. Business originals and manifests (photos, documents, voice).
# A missing folder fails the run instead of publishing an incomplete backup.
[[ -d "$DOCUMENT_ROOT" ]] || { echo "documents folder not found" >&2; exit 3; }
tar -C "$(dirname "$DOCUMENT_ROOT")" -czf "$PARTIAL/documents.tar.gz" "$(basename "$DOCUMENT_ROOT")"
tar -tzf "$PARTIAL/documents.tar.gz" > /dev/null

# 3. Runtime configuration (contains secrets; root-only file mode).
[[ -f "$RUNTIME_ENV" ]] || { echo "runtime.env not found" >&2; exit 3; }
cp "$RUNTIME_ENV" "$PARTIAL/runtime.env"
# Database container settings (secrets), needed to reinstall the database.
[[ -f "$POSTGRES_ENV" ]] || { echo "postgres .env not found" >&2; exit 3; }
cp "$POSTGRES_ENV" "$PARTIAL/postgres.env"

(cd "$PARTIAL" && sha256sum -- * > SHA256SUMS)
chmod 600 "$PARTIAL"/*
mv "$PARTIAL" "$TARGET"
trap - EXIT

# 4. Retention: remove completed backups older than KEEP_DAYS days.
#    Only folders named exactly YYYYMMDD-HHMMSS (digits) are touched.
find "$BACKUP_ROOT" -mindepth 1 -maxdepth 1 -type d \
    -regextype posix-extended -regex '.*/[0-9]{8}-[0-9]{6}' \
    -mtime +"$((KEEP_DAYS - 1))" -exec rm -rf -- {} +

SIZE="$(du -sh "$TARGET" | cut -f1)"
COUNT="$(find "$BACKUP_ROOT" -mindepth 1 -maxdepth 1 -type d -regextype posix-extended -regex '.*/[0-9]{8}-[0-9]{6}' | wc -l)"
echo "BACKUP OK $STAMP size=$SIZE kept=$COUNT"
