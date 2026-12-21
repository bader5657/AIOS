#!/usr/bin/env bash
# Restore test (F5): the newest daily backup is restored into a throwaway
# PostgreSQL container without network, then compared with the live data.
# The live database is only read. Prints counts only, never contents or secrets.
# Run as root: sudo bash /opt/aios-src/scripts/admin/aios_restore_test.sh
set -euo pipefail
umask 077

BACKUP_ROOT="${AIOS_BACKUP_ROOT:-/opt/aios/backups/daily}"
DOCUMENT_ROOT="${AIOS_BACKUP_DOCUMENT_ROOT:-/opt/aios/data/documents}"
RUNTIME_ENV="${AIOS_BACKUP_RUNTIME_ENV:-/opt/aios/runtime/config/runtime.env}"
CONTAINER="${AIOS_BACKUP_CONTAINER:-aios-postgres}"
TEST="aios-restore-test"
IMAGE="postgres:17-alpine"
DOCKER="${AIOS_BACKUP_DOCKER:-docker}"
WAIT="${AIOS_RESTORE_TEST_WAIT:-5}"

B="$(find "$BACKUP_ROOT" -mindepth 1 -maxdepth 1 -type d -regextype posix-extended \
    -regex '.*/[0-9]{8}-[0-9]{6}' -printf '%f\n' | sort | tail -1)"
[[ -n "$B" ]] || { echo "no backup found" >&2; exit 2; }
echo "BACKUP $B"
(cd "$BACKUP_ROOT/$B" && sha256sum -c --quiet SHA256SUMS)
echo "SIDIK OK"

"$DOCKER" rm -f "$TEST" > /dev/null 2>&1 || true
trap '"$DOCKER" rm -f "$TEST" > /dev/null 2>&1 || true' EXIT
"$DOCKER" run -d --rm --name "$TEST" --network none -e POSTGRES_PASSWORD=uji-sementara \
    -e POSTGRES_DB=aios_restore "$IMAGE" > /dev/null
for _ in $(seq 90); do
    "$DOCKER" logs "$TEST" 2>&1 | grep -q "init process complete" && break
    sleep 2
done
"$DOCKER" logs "$TEST" 2>&1 | grep -q "init process complete" || { echo "test database did not start" >&2; exit 3; }
sleep "$WAIT"
"$DOCKER" exec -i "$TEST" pg_restore -U postgres -d aios_restore --no-owner --no-privileges --exit-on-error \
    < "$BACKUP_ROOT/$B/aios-db.dump"
echo "PULIH OK"

# Exact row count of every table, as "table=count", the same query on both sides.
QUERY="SELECT string_agg(table_name || '=' || (xpath('/row/c/text()', query_to_xml(format(
'SELECT count(*) AS c FROM public.%I', table_name), false, true, '')))[1]::text, ' ' ORDER BY table_name)
FROM information_schema.tables WHERE table_schema = 'public' AND table_type = 'BASE TABLE';"
LIVE="$("$DOCKER" exec -i "$CONTAINER" sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -At' <<< "$QUERY")"
RESTORED="$("$DOCKER" exec -i "$TEST" psql -U postgres -d aios_restore -At <<< "$QUERY")"
echo "TABEL ASLI $(wc -w <<< "$LIVE") PULIH $(wc -w <<< "$RESTORED")"
SAME=false
if [[ "$LIVE" == "$RESTORED" ]]; then
    SAME=true
    echo "ISI SAMA"
else
    echo "BEDA (tabel=jumlah baris; data bisa bertambah sejak backup dibuat):"
    diff <(tr ' ' '\n' <<< "$LIVE") <(tr ' ' '\n' <<< "$RESTORED") || true
fi

echo "DOKUMEN BACKUP $(tar -tzf "$BACKUP_ROOT/$B/documents.tar.gz" | grep -vc '/$') ASLI $(find "$DOCUMENT_ROOT" -type f | wc -l)"
cmp -s "$BACKUP_ROOT/$B/runtime.env" "$RUNTIME_ENV" && echo "PENGATURAN SAMA" || echo "PENGATURAN BEDA (berubah sejak backup dibuat)"
"$DOCKER" rm -f "$TEST" > /dev/null 2>&1 || true
trap - EXIT
echo "PERCOBAAN DIHAPUS"
# CTO (CT1): the web page 🛠️ Teknis shows when the last restore test ran; date and result only.
STATUS_DIR="${AIOS_STATUS_DIR:-/opt/aios/data/status}"
mkdir -p "$STATUS_DIR" && chmod 755 "$STATUS_DIR"
printf '{"at": "%s", "same": %s, "backup": "%s"}\n' "$(date -Iseconds)" "$SAME" "$B" > "$STATUS_DIR/pemulihan.json"
chmod 644 "$STATUS_DIR/pemulihan.json"
echo "TERCATAT"
