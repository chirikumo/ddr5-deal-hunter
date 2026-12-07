# Authenticated deployment with Docker

Use this deployment when the dashboard needs a login or must run on a server. The [desktop installation](../README.md#install-on-your-computer) provides direct access from the same computer.

## Start Compose

Install [Docker and the Compose plugin](https://docs.docker.com/compose/install/). Copy `.env.example` to `.env`, restrict access to that file and build the image.

```sh
cp .env.example .env
chmod 600 .env
docker compose build
docker compose run --rm --no-deps hunter python -m hunter.auth
```

Choose an administrator password with at least 16 characters. The command prints a salted password hash. Put that hash in `HUNTER_PASSWORD_HASH` in `.env`, then start the application.

```sh
docker compose up -d
docker compose ps
docker compose logs -f hunter
```

Open [the dashboard](http://127.0.0.1:8000/) and sign in as `admin` or the user configured in `HUNTER_USER`. The default Compose port is bound to the host's loopback interface. For private access from another machine, use a VPN on the host or forward the loopback port using SSH.

```sh
ssh -N -L 8000:127.0.0.1:8000 user@server
```

## Publish through HTTPS

Point a public hostname to the host, ensure TCP ports 80 and 443 are reachable, and set `HUNTER_DOMAIN` and `HUNTER_SECURE_COOKIES=1` in `.env`. The additional Compose file runs Caddy to acquire and renew TLS certificates.

```sh
docker compose -f compose.yaml -f compose.public.yaml up -d --build
docker compose -f compose.yaml -f compose.public.yaml logs -f caddy hunter
```

Enable Docker at startup if you want the stack to start after a reboot. Keep one process per SQLite data directory. Verify that outbound HTTPS and, when configured, SMTP work from the host.

## Back up and restore

Compose stores the database in the `hunter-data` volume. The bot creates daily SQLite backups and keeps 14 by default. Select **Administration → Sauvegarder et télécharger** to download a copy. Restrict access to backups because they include application data and session hashes.

To restore, place the backup in the project directory as `hunter-restore.sqlite3`. Export a copy of the current database first. The following commands stop the app, check the incoming database, clear restored sessions, and replace the database. Start the server with the same Compose files you normally use.

```sh
docker compose stop hunter
docker compose run --rm --no-deps -T hunter python -c "import os,sqlite3,sys; p='/data/restore.tmp'; open(p,'wb').write(sys.stdin.buffer.read()); c=sqlite3.connect(p); assert c.execute('PRAGMA integrity_check').fetchone()==('ok',); c.execute('DELETE FROM sessions'); c.commit(); c.close(); [os.unlink(f) for f in ('/data/hunter.sqlite3-wal','/data/hunter.sqlite3-shm') if os.path.exists(f)]; os.replace(p,'/data/hunter.sqlite3')" < hunter-restore.sqlite3
docker compose up -d
```

When rotating the administrator password, keep the service stopped and clear old sessions before restarting.

```sh
docker compose run --rm --no-deps hunter python -c "import sqlite3; c=sqlite3.connect('/data/hunter.sqlite3'); c.execute('DELETE FROM sessions'); c.commit(); c.close()"
```
