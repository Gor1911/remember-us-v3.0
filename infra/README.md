# Infra — VPS deploy

Push to `main` → CI (ruff, pytest, lint, tsc, build) → images pushed to GHCR
(`ghcr.io/gor1911/remember-us-{backend,frontend}:<sha>`) → `deploy` job copies
`infra/` to the VPS and runs `deploy.sh <sha>` (pre-deploy DB dump → pull → migrate → up → smoke check).

## First-time setup

1. CI key pair (local):
   ```bash
   ssh-keygen -t ed25519 -f remember-us-ci -N "" -C remember-us-ci
   ```
2. VPS (Ubuntu/Debian, as root):
   ```bash
   ssh root@<VPS_IP> "mkdir -p /opt/remember-us"
   scp -r infra root@<VPS_IP>:/opt/remember-us/
   ssh root@<VPS_IP> "bash /opt/remember-us/infra/bootstrap.sh '$(cat remember-us-ci.pub)'"
   ssh root@<VPS_IP> "nano /opt/remember-us/infra/.env.prod"   # fill CHANGE_ME / YOUR_VPS_IP
   ```
3. GitHub → Settings → Secrets and variables → Actions:
   - Secrets: `VPS_HOST` (IP), `VPS_USER` (`deploy`), `VPS_SSH_KEY` (contents of `remember-us-ci`)
   - Variables: `PUBLIC_HOST` (`empireoflegacy.online`) and optional `PUBLIC_SCHEME` (`http` by default, `https`
     once HTTPS is set up). Both are baked into the frontend bundle (API URL, canonical/OG links, sitemap).
   - Host key: `ssh-keyscan <VPS_IP> | grep -v "^#" >> infra/known_hosts` and commit (public, not a secret)
4. Push to `main` (or Actions → CI → Run workflow on `main`). Then create the admin once:
   ```bash
   ssh deploy@<VPS_IP>
   cd /opt/remember-us/infra && docker compose --env-file .env.prod exec backend python manage.py createsuperuser
   docker compose --env-file .env.prod exec backend python manage.py enroll_admin_totp <email>
   ```
   The second command prints a QR code for an authenticator app: administrators can't sign in without a code.

## Day to day

| Task | Command (on VPS, in `/opt/remember-us/infra`) |
|------|------|
| Rollback | `bash deploy.sh <previous-commit-sha>` (images must be pullable — `docker login ghcr.io` with a PAT if the package is private) |
| Logs | `docker compose --env-file .env.prod logs -f backend` |
| Manual backup | `bash backup.sh` (cron runs it daily at 03:00, keeps 7 days in `/opt/remember-us/backups`; see Off-server backups) |
| Root inside the backend image | The image runs as `app` (uid 10001), so `exec`/`run` are unprivileged; add `--user root` when you really need root. `deploy.sh` chowns the media/static volumes back to 10001 |
| New phone for an administrator | `docker compose --env-file .env.prod exec backend python manage.py enroll_admin_totp <email>` |
| Preview password | edit `PREVIEW_AUTH` in `.env.prod`, then `bash deploy.sh <deployed-commit-sha>` |

## Private preview (basic auth)

Until launch the whole site asks for a login and password, so outsiders can't open it.

- Set `PREVIEW_AUTH=user:password` in `.env.prod`. Use no quotes or spaces, and the first `:` separates user and password.
  `deploy.sh` writes `infra/.htpasswd` (apr1 hash, via `openssl`) on every deploy and checks that `/` returns 401
  without a password.
- Exempt: `/api/` and `/media/`. The app sends its own `Authorization: Bearer` header, which uses the same header as
  basic auth, and Stripe calls `/api/v1/payments/webhook/`. Pages, `/admin` and `/static` stay closed.
- Guests scanning a QR code also get the password prompt while the preview is on.
- Over plain HTTP the password travels unencrypted (base64), so it keeps strangers out but isn't strong protection.
  Don't reuse an important password here.
- **Launch:** set `PREVIEW_AUTH=` (empty) and deploy. nginx then runs with `auth_basic off`.
- If `deploy.sh` is bypassed (a bare `docker compose up`), nginx defaults to closed. With an empty `.htpasswd`
  nobody gets in, so the site fails closed rather than open.

## HTTPS

- Domain `empireoflegacy.online`; Let's Encrypt certificate from certbot on the host (webroot `/var/www/certbot`,
  served by nginx on port 80). `certbot.timer` renews it, and the deploy hook in
  `/etc/letsencrypt/renewal-hooks/deploy/` reloads the nginx container.
- nginx terminates TLS on container port 443. Two setups, set in `.env.prod`:
  - **Site alone on the server** (current prod): `NGINX_TLS_PUBLISH=443` and `NGINX_PROXY_PROTOCOL=` (empty).
    nginx is published straight on `:443`.
  - **Behind a host SNI router** (default when both are unset): published only on `127.0.0.1:8443` with the PROXY
    protocol; a TCP passthrough on the host's `:443` forwards the site's connections there (host-level, not managed
    by this repo).
- Port 80 only answers ACME challenges and redirects everything else to `https://empireoflegacy.online`.
- `.env.prod`: `PUBLIC_SCHEME=https`, `HTTPS_ENABLED=true` (Secure cookies), https origins in `CORS_ALLOWED_ORIGINS`
  and `FRONTEND_URL`. GitHub variable `PUBLIC_SCHEME=https`.
- HSTS (sent by nginx) is `max-age=86400` without preload for now.

## Email

The `celery` container sends all emails (password reset, payment, approval, changes requested, portrait ready) and
retries for about half an hour when the mail server fails. To turn on real delivery:

1. Verify the sending domain at the mail service and add its SPF, DKIM and DMARC records to DNS.
2. In `.env.prod` set `EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend`, the `EMAIL_HOST*` values and a
   `DEFAULT_FROM_EMAIL` on that domain, then deploy.
3. Request a password reset for your own account and check that it arrives; errors are in `logs celery`.

To start without a sending domain, use a Gmail mailbox instead of step 1: turn on 2-Step Verification, create an app
password and set `EMAIL_HOST=smtp.gmail.com`, `EMAIL_PORT=587`, `EMAIL_USE_TLS=True`, `EMAIL_HOST_USER` to the full
address and `EMAIL_HOST_PASSWORD` to the app password without spaces. `DEFAULT_FROM_EMAIL` must use the same address.
Gmail limits the number of emails per day. The server must be able to reach the port: some hosts block outgoing SMTP.

## QR links

nginx sends `/q/<token>` to Django (`/api/v1/qr/<token>/open/`), which counts the scan and redirects to the memorial.
Any error falls back to the frontend page at the same URL, which explains that the code can't be opened.

## Isolation

- Networks: `front` (nginx, frontend), `app` (nginx, backend, celery), `data` (backend, celery, db, redis; no
  internet). The frontend cannot reach Django, PostgreSQL or Redis directly.
- Redis asks for `REDIS_PASSWORD` (`openssl rand -hex 32`); the same value goes into `REDIS_URL`,
  `CELERY_BROKER_URL` and `CELERY_RESULT_BACKEND`. `deploy.sh` checks these settings before it changes anything.
- The CI key in `~deploy/.ssh/authorized_keys` starts with `restrict`. A user in the `docker` group is as powerful
  as root, so the real protection is on GitHub: protected `main` and a required reviewer for the `production`
  environment.

## Deleted data

A deleted memorial or photo disappears from the site at once and is erased from the disk 30 days later, together
with QR scan and sign-in records older than 90 days. The nightly `backup.sh` does it when `.env.prod` has
`PURGE_DELETED=true`. Before turning it on, look at the list:
`docker compose --env-file .env.prod exec backend python manage.py purge_deleted --dry-run`.

Photos lose their EXIF (place, phone, time) on upload. For photos uploaded before that, run once
`manage.py strip_photo_metadata --dry-run`, then the same without `--dry-run`.

## Off-server backups

`backup.sh` keeps 7 days on the server itself. With `infra/.env.backup` in place it also uploads the database and
media to S3-compatible storage with [restic](https://restic.net): encrypted before upload, only changed data is sent.
Copies are kept for 14 days and 8 weeks, then erased, so data deleted from the server leaves the backups within
about two months.

**Set up once** (as `deploy`, in `/opt/remember-us/infra`):

1. Create a private bucket at a different provider than the server, and a key limited to that bucket. Turn on
   object versioning if the provider has it, with old versions expiring after 30 days: the server's key can delete
   copies, so this protects them if the server is ever broken into.
2. `cp .env.backup.example .env.backup && chmod 600 .env.backup`, fill it in.
3. Save `RESTIC_PASSWORD` and a copy of `.env.prod` in a password manager. Neither is in the backup, and without the
   password the copies are unreadable.
4. `bash offsite-backup.sh init && bash backup.sh && bash offsite-backup.sh restore-test`
5. On a server set up before this feature, re-run `bootstrap.sh` as root to add the monthly restore test to cron.

`restore-test` loads the latest copy into a throwaway PostgreSQL and checks that every media file is there. It needs
free disk space for one full copy. Logs: `backups/backup.log`, `backups/restore-test.log`. `BACKUP_PING_URL` and
`RESTORE_TEST_PING_URL` let a monitoring service alert you when either stops succeeding.

**Recover on a new server:** run `bootstrap.sh`, put back `.env.prod` and `.env.backup`, then:

```bash
cd /opt/remember-us/infra
DC="docker compose --env-file .env.prod"
bash offsite-backup.sh restore /opt/remember-us/restore
$DC up -d --wait db        # database only: the dump must load before migrations create tables
$DC exec -T db sh -c 'gunzip -c | psql -q -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" "$POSTGRES_DB"' \
  < /opt/remember-us/restore/staging/db.sql.gz
$DC run --rm --no-deps -T --user root -v /opt/remember-us/restore/app/mediafiles:/from:ro \
  --entrypoint cp backend -a /from/. /app/mediafiles/
bash deploy.sh <commit-sha>
```

Then open a memorial and delete `/opt/remember-us/restore` as root: it holds personal data.
