# Arafa staging server

A separate copy of the client's Odoo 16 for testing, away from the AWS server
that runs the live store. Runs this repository's code with Docker.

The sandbox repo is public, so the server can clone it without a key.

Recommended host: a Hetzner Cloud CX23 (2 vCPU, 4 GB RAM, Ubuntu 24.04).

## 1. Create the server
Create the server with your SSH key, and point a DNS name (for example
`staging.yourdomain.com`) at its IP address.

## 2. Install
```bash
ssh root@SERVER_IP
git clone https://github.com/sublimeinterwebz/arafa-odoo16-sandbox.git /opt/arafa
STAGING_DOMAIN=staging.yourdomain.com bash /opt/arafa/deploy/staging/setup.sh
```
`setup.sh` installs Docker, opens only ports 22/80/443, clones this repo to
`/opt/arafa`, writes random passwords to `.env` and `odoo.conf` (never
committed), schedules a nightly backup and starts Odoo, Postgres and Caddy
(automatic HTTPS).

## 3. Load the client's data
Ask the server owner for a backup of the **staging** database. Either of these works:
- an Odoo backup zip (database + filestore), or
- `pg_dump -Fc staging > staging.dump` plus the folder `filestore/staging`.

Copy it to the server, then:
```bash
cd /opt/arafa/deploy/staging
bash restore.sh /root/staging.zip
# or: bash restore.sh /root/staging.dump /root/filestore/staging
```
The restore **neutralizes** the copy: outgoing mail, scheduled jobs that talk
to outside services and real payment providers are switched off, so the
staging server can never email customers or take money.

## 4. Update the code
```bash
cd /opt/arafa && git pull && cd deploy/staging && docker compose restart odoo
```
After pulling a new or changed module, upgrade it:
```bash
docker compose run --rm --no-deps --entrypoint python3 odoo /opt/odoo/odoo-bin \
  -c /etc/odoo/odoo.conf -d staging -u arafa_website_design --stop-after-init
docker compose restart odoo
```
