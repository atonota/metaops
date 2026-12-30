#!/bin/sh
# Run on the host after a status update. No database or container access inside TaskX.
set -eu
umask 077
cd /opt/mo-temporal/taskx
out=/opt/mo-temporal/arsiv/hareket.json
tmp=$(mktemp "$out.XXXXXXXX")
trap 'rm -f "$tmp"' EXIT
docker exec -i mo-plane-plane-db-1 sh -c '
    PGOPTIONS="-c default_transaction_read_only=on -c statement_timeout=10000 -c timezone=Europe/Istanbul" \
        psql -w -h /var/run/postgresql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -XqAt -v ON_ERROR_STOP=1
' <hareket.sql >"$tmp"
python3 -IB hareket.py "$tmp"
chown 65534:65534 "$tmp"
chmod 0400 "$tmp"
mv -f "$tmp" "$out"
