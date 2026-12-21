#!/usr/bin/env bash
# Nightly backup of the staging database and filestore. Keeps the last 7.
set -euo pipefail
cd /opt/arafa/deploy/staging
OUT=/var/backups/arafa
STAMP=$(date +%Y%m%d-%H%M)
mkdir -p "$OUT"
docker compose exec -T db pg_dump -U odoo -Fc staging > "$OUT/staging-$STAMP.dump"
docker compose exec -T odoo tar -C /var/lib/odoo/filestore -cz staging > "$OUT/filestore-$STAMP.tar.gz"
ls -1t "$OUT"/staging-*.dump | tail -n +8 | xargs -r rm --
ls -1t "$OUT"/filestore-*.tar.gz | tail -n +8 | xargs -r rm --
echo "$(date) backup ok: $STAMP"
