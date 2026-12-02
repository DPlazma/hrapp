# HR Portal

School HR workflow portal — planned absence requests, return-to-work, and configurable forms. Integrates with Arbor MIS.

## Quick start

```bash
cp .env.example .env
# Edit .env with database credentials and SSO keys

docker compose up --build
```

Open http://localhost:8000

Create a superuser:

```bash
docker compose exec web python manage.py createsuperuser
```

## First-time setup

1. Sign in as superuser (or promote a user via Django admin)
2. **Settings → Arbor** — enter Developer Portal credentials and test connection
3. **Settings → Arbor → Import staff** — pull staff from Arbor
4. **Settings → Who does what** — assign BM, Deputy Head, Head, PA/HR reviewer
5. **Settings → Portal** — set office phone for sickness call-in message
6. **Settings → Forms** — customise RTW / absence questions (JSON editor for now)
7. **Settings → Email** — Office 365 SMTP when ready for notifications

## Arbor sickness poll

Run manually or via cron:

```bash
docker compose exec web python manage.py poll_arbor_absences
```

## Data protection

Draft DPIA / DPO briefing for this portal: [`docs/DATA_PROTECTION_DPIA.md`](docs/DATA_PROTECTION_DPIA.md).  
Signed DPIA, RoPA, and staff privacy notice belong in the school’s DPO / GDPR store; keep the repo file as the technical annex and update it when processing changes.

## Stack

- Django 5 + PostgreSQL
- django-allauth (Microsoft Entra + Google SSO)
- Arbor GraphQL reads / REST writes (ported from AssessApp)
- Docker Compose
