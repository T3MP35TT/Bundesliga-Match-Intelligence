# Docker runbook

The repository includes a root-level `docker-compose.yml`, a `Dockerfile`, and `.dockerignore`.

## Prerequisites

- Docker Desktop with the Linux engine enabled.
- Windows PowerShell.
- A project `.env` created from `.env.example` with the same PostgreSQL credentials used by the application.

## Start the complete stack

```powershell
Copy-Item .env.example .env   # only on a first setup; never overwrite an existing .env
# Edit .env and set POSTGRES_PASSWORD to a strong local password.
docker compose config
docker compose up -d --build
docker compose ps
```

Services:

- `db`: PostgreSQL 16 + PostGIS, persistent named volume `pgdata`, health check via `pg_isready`.
- `dashboard`: Streamlit on port 8501; waits for the healthy database and connects to host `db` inside the Compose network.

Open `http://localhost:8501` after the dashboard container becomes healthy.

## Run only PostgreSQL and use Windows Python

```powershell
docker compose up -d db
docker compose ps
.\.venv\Scripts\python.exe -m streamlit run app.py
```

## Useful commands

```powershell
docker compose logs -f db
docker compose logs -f dashboard
docker compose restart dashboard
docker compose down
```

`docker compose down` stops and removes the containers but preserves the named database volume. **Do not use `docker compose down -v`** unless you intentionally want to delete the PostgreSQL database volume.

Docker Desktop itself is installed on the machine, not embedded inside a repository. The Compose and Dockerfile definitions are the reproducible project configuration.
