# HRapp — Backup & Restore

## What is backed up

| Data | Location | In snapshot? |
|------|----------|--------------|
| All portal data (users, workflows, policies, settings, cases…) | Postgres volume | `database.dump` |
| Uploaded files (absence evidence, policy logos) | Docker volume `hrapp_media_files` | `media.tar.gz` |
| Secrets / server config | `~/hrapp/.env` | `env.bak` (host script only) |

Code is rebuilt from git / rsync — not required in the snapshot.

A snapshot folder looks like:

```
backups/2026-09-16_02-15-00/
  database.dump
  media.tar.gz
  env.bak
  manifest.txt
```

## Daily automatic backup

### Host script (recommended)

```bash
chmod +x scripts/backup.sh scripts/restore.sh
./scripts/backup.sh
```

Schedule (example — 02:15 daily):

```cron
15 2 * * * /home/dplaza_da/hrapp/scripts/backup.sh >> /home/dplaza_da/hrapp/backups/backup.log 2>&1
```

Or use the `backup-scheduler` Docker service in `docker-compose.prod.yml` (runs once per day).

Retention defaults to **30 days**. Override with `BACKUP_RETENTION_DAYS=14`.

Optional off-site copy — add to `.env`:

```env
BACKUP_REMOTE=user@backup-server:/backups/hrapp
```

### Settings → Backup

Admins can also:

- Create a snapshot now
- Download a snapshot zip (database + media; no `.env`)
- Restore from a listed snapshot (type `RESTORE` to confirm)

UI restore is for convenience on a healthy server. For a dead host, use the shell restore below.

## Dead-server recovery

1. Rebuild / provision the host and Docker
2. Restore the HRapp code to `~/hrapp` (git clone or rsync)
3. Copy `env.bak` from the snapshot to `~/hrapp/.env` (`chmod 600`)
4. `docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d`
5. Wait until Postgres is healthy
6. Restore the snapshot:

```bash
./scripts/restore.sh backups/2026-09-16_02-15-00 --yes
```

7. Confirm login at https://hrapp.westgate.leicester.sch.uk

## Partial restore

```bash
./scripts/restore.sh backups/… --database-only
./scripts/restore.sh backups/… --media-only
```

## Configuration

| Variable | Default | Description |
|----------|---------|-------------|
| `BACKUP_RETENTION_DAYS` | `30` | Delete local backups older than this |
| `BACKUP_DB_CONTAINER` | `hrapp-db-1` | Postgres container name |
| `BACKUP_WEB_CONTAINER` | `hrapp-web-1` | Web container name |
| `BACKUP_MEDIA_VOLUME` | `hrapp_media_files` | Media Docker volume |
| `BACKUP_REMOTE` | _(empty)_ | Optional rsync destination |
| `BACKUP_ROOT` | `./backups` | Where snapshots are stored |

## Security notes

- Snapshots contain **personal / sensitive HR data** — store them only on trusted disks and restrict directory permissions
- `env.bak` contains passwords and API keys — never commit it; prefer offline / encrypted off-site copies
- Download from Settings → Backup is limited to portal admins and excludes `.env`
