#!/usr/bin/env bash
# One-time setup of the Arafa staging server on a fresh Ubuntu 24.04 machine.
# Usage (as root):  STAGING_DOMAIN=staging.example.com bash setup.sh
set -euo pipefail

: "${STAGING_DOMAIN:?Set STAGING_DOMAIN, e.g. STAGING_DOMAIN=staging.example.com}"
REPO_URL="${REPO_URL:-https://github.com/sublimeinterwebz/arafa-odoo16-sandbox.git}"
REPO_BRANCH="${REPO_BRANCH:-main}"
APP_DIR=/opt/arafa

echo "== Docker"
if ! command -v docker >/dev/null; then
    apt-get update -y
    apt-get install -y ca-certificates curl git ufw
    curl -fsSL https://get.docker.com | sh
fi

echo "== Firewall: SSH, HTTP, HTTPS only"
ufw allow OpenSSH
ufw allow 80/tcp
ufw allow 443/tcp
ufw --force enable

echo "== Code"
if [ ! -d "$APP_DIR/.git" ]; then
    git clone --branch "$REPO_BRANCH" "$REPO_URL" "$APP_DIR"
fi
cd "$APP_DIR/deploy/staging"

echo "== Secrets (kept only on this server)"
if [ ! -f .env ]; then
    DB_PASSWORD=$(openssl rand -hex 24)
    ADMIN_PASSWD=$(openssl rand -hex 24)
    printf 'DB_PASSWORD=%s\nSTAGING_DOMAIN=%s\n' "$DB_PASSWORD" "$STAGING_DOMAIN" > .env
    sed -e "s/__DB_PASSWORD__/$DB_PASSWORD/" -e "s/__ADMIN_PASSWD__/$ADMIN_PASSWD/" odoo.conf.example > odoo.conf
    chmod 600 .env odoo.conf
    echo "Odoo master password (database manager): $ADMIN_PASSWD"
    echo "It is also in $APP_DIR/deploy/staging/odoo.conf"
fi
# The odoo user in the container (uid 101) must read the config.
chown 101:101 odoo.conf

echo "== Nightly backup at 02:00, last 7 kept in /var/backups/arafa"
install -m 755 backup.sh /usr/local/bin/arafa-backup
echo "0 2 * * * root /usr/local/bin/arafa-backup >> /var/log/arafa-backup.log 2>&1" > /etc/cron.d/arafa-backup

echo "== Start"
docker compose up -d
echo "Done. Next: restore the owner's backup with restore.sh, then open https://$STAGING_DOMAIN"
