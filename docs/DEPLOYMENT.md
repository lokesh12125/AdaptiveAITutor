# Deploying ExplainGrade-AI

This guide puts the whole stack (PostgreSQL, API, job worker, web app, optional HTTPS) on one
Linux server with Docker. It takes about 20 minutes, most of it the first image build.

## 1. What you need

| Item | Notes |
|---|---|
| A server | Ubuntu 22.04/24.04 (any Linux with Docker works). **2 vCPU, 4 GB RAM, 20 GB disk** minimum: the API loads a sentence-embedding model (~1.5 GB RAM with PyTorch). |
| Docker | Docker Engine 24+ with the Compose plugin 2.24+ (`docker compose version`). |
| An LLM API key | `GEMINI_API_KEY` (free tier works for a class), or `OPENAI_API_KEY` / `ANTHROPIC_API_KEY`. Without one, the app runs but cannot grade. |
| A domain (for HTTPS) | An `A` record pointing at the server, and ports 80 and 443 open. |

Rough LLM cost: each answer is graded 3 times (`GRADING_SAMPLES=3`), about 3–4k tokens per
grading. Lower `GRADING_SAMPLES` to 1 to cut cost (confidence is then capped at 75%), and use
`STUDENT_EVALUATIONS_PER_HOUR` to cap usage per student.

## 2. Configure

```bash
git clone <your repository URL> explaingrade && cd explaingrade
cp .env.example .env
```

Edit `.env` and set at least:

```ini
GEMINI_API_KEY=...                 # your key; never commit .env
POSTGRES_PASSWORD=...              # URL-safe, e.g. output of: openssl rand -hex 24
ADMIN_PASSWORD=...                 # 10+ characters; or leave empty and read the generated one
ALLOW_RULE_BASED_FALLBACK=false    # report failures instead of guessing (default)
```

Optional: `CORS_ORIGINS=https://your.domain` (not needed: the web app and API share an origin),
`WEB_PORT` (default 8080), `ALLOW_STUDENT_SIGNUP=false` to stop self sign-up.

## 3. Start

```bash
docker compose up -d --build
docker compose ps                                   # wait until api and web are "healthy"
docker compose exec api python scripts/manage.py seed-questions
```

Open `http://<server>:8080` and sign in as `admin`. If you left `ADMIN_PASSWORD` empty:

```bash
docker compose exec api cat data/initial_admin_password.txt
```

Change the password on the **Account** page, then delete that file:

```bash
docker compose exec api rm data/initial_admin_password.txt
```

## 4. HTTPS

With a domain pointing at the server:

```bash
DOMAIN=grade.example.edu docker compose --profile https up -d
```

Caddy obtains and renews a Let's Encrypt certificate automatically and adds HSTS. Put
`DOMAIN=grade.example.edu` in `.env` to make it permanent. Close port 8080 in the firewall
afterwards so all traffic goes through HTTPS.

Behind your own load balancer instead? Point it at port 8080 and let it terminate TLS.

## 5. Check the deployment

* Sign in as an admin and open **Overview**: the **deployment check** lists anything insecure or
  misconfigured (demo passwords, auth disabled, no LLM key, leftover password file, …) with the fix.
* `curl https://<domain>/health` → `"llm_providers": ["gemini"]` confirms the key is loaded.
* Grade one answer on **Try the grader** with a sample answer.

## 6. Operate

| Task | Command |
|---|---|
| Logs | `docker compose logs -f api worker web` |
| Update to a new version | `git pull && docker compose up -d --build` (migrations run automatically) |
| Back up the database | `docker compose exec db pg_dump -U explaingrade explaingrade > backup-$(date +%F).sql` |
| Back up documents and secrets | `docker run --rm -v explaingrade_appdata:/data -v "$PWD":/out alpine tar czf /out/appdata.tgz -C /data .` |
| Restore the database | `docker compose exec -T db psql -U explaingrade explaingrade < backup.sql` |
| Add a teacher | Account page → **Add user**, or `docker compose exec api python scripts/manage.py create-user NAME --role teacher` |
| Reset a password | `docker compose exec api python scripts/manage.py set-password NAME` |
| More grading throughput | `docker compose up -d --scale worker=2` (background jobs); one API process handles ~40 concurrent requests |

The volume name prefix (`explaingrade_`) is the project folder name; check it with
`docker volume ls`.

## 7. Security checklist

- [ ] `.env` is not in version control (it is in `.gitignore`) and readable only by the deploy user.
- [ ] `ADMIN_PASSWORD` changed after first sign-in; `initial_admin_password.txt` deleted.
- [ ] No demo accounts (`SEED_DEMO_USERS=false`); the deployment check shows no critical items.
- [ ] HTTPS enabled; port 8080 closed to the internet. The API port (8000) is bound to localhost
      by design.
- [ ] Regular `pg_dump` backups stored off the server.
- [ ] `ALLOW_STUDENT_SIGNUP` matches your policy; `STUDENT_EVALUATIONS_PER_HOUR` set to protect
      your LLM quota.

## 8. What runs where

```
Internet ──► Caddy :443 (optional, TLS) ──► web (nginx) :80 ──► React app (static files)
                                                       └──► /api, /evaluate, /docs … ──► api :8000 (FastAPI)
                                                                                         ├──► db (PostgreSQL)
                                                                                         └──► LLM providers
                                                       worker (background jobs) ──► db
```

nginx serves the built app with long-lived caching for hashed assets, gzip, a strict Content
Security Policy and security headers, and forwards API paths with a 180-second timeout (grading
makes several LLM calls).
