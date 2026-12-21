#!/usr/bin/env bash
# Restore a copy of the client's staging database into this server, then
# neutralize it so it can never email customers, run real payments or
# talk to outside services.
#
# Usage, from /opt/arafa/deploy/staging:
#   bash restore.sh backup.zip                  # Odoo backup zip (dump.sql + filestore)
#   bash restore.sh staging.dump filestore_dir  # pg_dump -Fc file + filestore folder
set -euo pipefail
cd "$(dirname "$0")"
DB=staging
SRC="${1:?Give the backup zip, or the pg_dump file and the filestore folder}"
FILESTORE="${2:-}"

echo "== Stop Odoo while restoring"
docker compose stop odoo

run_odoo() {
    docker compose run --rm --no-deps -T --entrypoint python3 \
        -v "$(realpath "$(dirname "$SRC")")":/restore:ro odoo /opt/odoo/odoo-bin -c /etc/odoo/odoo.conf "$@"
}

if [[ "$SRC" == *.zip ]]; then
    echo "== Restore Odoo backup zip, neutralized"
    run_odoo db load --force --neutralize "$DB" "/restore/$(basename "$SRC")"
else
    : "${FILESTORE:?With a pg_dump file, also give the filestore folder}"
    echo "== Restore pg_dump"
    docker compose exec -T db dropdb -U odoo --if-exists "$DB"
    docker compose exec -T db createdb -U odoo "$DB"
    docker compose exec -T db pg_restore -U odoo -d "$DB" --no-owner --no-acl < "$SRC"
    echo "== Copy filestore"
    docker compose run --rm --no-deps -T --entrypoint bash -u root \
        -v "$(realpath "$FILESTORE")":/fs:ro odoo -c \
        "mkdir -p /var/lib/odoo/filestore/$DB && cp -a /fs/. /var/lib/odoo/filestore/$DB/ && chown -R odoo:odoo /var/lib/odoo/filestore"
    echo "== Neutralize"
    run_odoo neutralize -d "$DB"
fi

echo "== Extra safety: no outgoing mail servers, payment providers in test/disabled"
docker compose exec -T db psql -U odoo -d "$DB" -v ON_ERROR_STOP=1 <<'SQL'
UPDATE ir_mail_server SET active = false;
UPDATE fetchmail_server SET active = false WHERE EXISTS (SELECT 1 FROM information_schema.tables WHERE table_name = 'fetchmail_server');
UPDATE payment_provider SET state = 'disabled' WHERE code NOT IN ('cash_on_delivery', 'none');
UPDATE payment_provider SET state = 'test' WHERE code = 'cash_on_delivery' AND state = 'enabled';
SQL

echo "== Start Odoo"
docker compose start odoo
echo "Restored and neutralized. Log in with the same users as the client's staging site."
