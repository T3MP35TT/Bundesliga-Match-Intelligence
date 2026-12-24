# Cloud deployment (separate from the local Docker release)

This branch supports a hosted read-only Streamlit dashboard with Neon PostgreSQL and an optional private Cloudflare R2 portrait store. The Windows Docker release remains the default: `APP_MODE=local` and the existing local `.env` configuration continue to be used.

## 1. Architecture and safety boundaries

- **Streamlit Community Cloud** runs `app.py` and reads analytical data from Neon using a read-only PostgreSQL role.
- **Neon PostgreSQL** contains the restored project database and the current-squad portrait metadata tables.
- **Cloudflare R2** stores portrait PNG objects in a private bucket. The dashboard reads an object only when `ENABLE_API_FOOTBALL_IMAGE_DISPLAY` is explicitly enabled.
- **GitHub Actions** runs `scripts/sync_player_images_r2.py` once per day. It invokes the existing current-squad collector for 2026/27 BL1 + BL2, persists resumable state in R2, uploads portraits, and updates the Neon portrait metadata tables.
- The long-running Docker `player-image-collector` service is not used by this cloud workflow.

The cloud dashboard is configured with a read-only database URL. The ETL pipeline refuses to run whenever `APP_MODE=cloud`; do not give the hosted dashboard a database-owner credential. Run any future data maintenance from a separate operator environment, not from the hosted app.

## 2. Create and populate Neon

1. Create a PostgreSQL project in [Neon](https://neon.com/).
2. Copy the **direct** connection string for the initial restore. Do not use the `-pooler` endpoint for `pg_restore`.
3. From PowerShell in the cloud worktree, set the direct connection string in the current shell (do not put it in a tracked file):

   ```powershell
   $env:NEON_DIRECT_URL = "postgresql://USER:PASSWORD@DIRECT-HOST/DBNAME?sslmode=require"
   pg_restore --no-owner --no-privileges --exit-on-error --dbname "$env:NEON_DIRECT_URL" .\database\capstone_submission.dump
   ```

   Run this against a newly created, empty Neon database. Do not add `--clean` to an existing database unless you intentionally want objects replaced.

4. Create a dedicated read-only role using the Neon SQL Editor while connected as the database owner. Replace the password placeholder and grant future table access to the actual owner role used for later schema changes:

   ```sql
   CREATE ROLE bmi_app_readonly LOGIN PASSWORD 'REPLACE_WITH_A_LONG_RANDOM_PASSWORD';
   GRANT CONNECT ON DATABASE capstone TO bmi_app_readonly;
   GRANT USAGE ON SCHEMA public TO bmi_app_readonly;
   GRANT SELECT ON ALL TABLES IN SCHEMA public TO bmi_app_readonly;
   GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO bmi_app_readonly;
   -- Replace DATABASE_OWNER with the actual owning role shown by Neon.
   ALTER DEFAULT PRIVILEGES FOR ROLE DATABASE_OWNER IN SCHEMA public
     GRANT SELECT ON TABLES TO bmi_app_readonly;
   ALTER DEFAULT PRIVILEGES FOR ROLE DATABASE_OWNER IN SCHEMA public
     GRANT USAGE, SELECT ON SEQUENCES TO bmi_app_readonly;
   ```

5. Save two Neon URLs separately:
   - **Direct writer URL** for GitHub Actions (`NEON_DATABASE_URL`).
   - **Pooled read-only URL** for Streamlit Cloud (`DATABASE_URL`). The pooled host contains `-pooler`; use `sslmode=require`.

The first successful GitHub Actions portrait job creates `player_portrait` and `player_portrait_alias` using `sql/05_player_portraits.sql`. Grant the read-only role access after the table is created:

```sql
GRANT SELECT ON player_portrait, player_portrait_alias TO bmi_app_readonly;
```

## 3. Create private Cloudflare R2 storage

1. Create a private bucket in [Cloudflare R2](https://developers.cloudflare.com/r2/get-started/s3/). No public bucket domain is required by this design.
2. Create an R2 API token scoped to this bucket with **Object Read & Write** permission for GitHub Actions.
3. Create a separate token scoped to the same bucket with **Object Read** permission for the Streamlit app. Never reuse the write token in Streamlit secrets.
4. Copy the R2 account ID, bucket name, access key IDs and secret access keys. The S3 endpoint is `https://<ACCOUNT_ID>.r2.cloudflarestorage.com`; the S3 region is `auto`.

The workflow stores player images at `players/<player_id>.png` and resumable collector JSON/CSV state under `_state/`. Do not make the bucket public just to make images display.

## 4. Configure GitHub Actions secrets

Push the `cloud-deploy` branch to GitHub. In repository **Settings → Branches**, set `cloud-deploy` as the default branch so the scheduled workflow is eligible to run. GitHub only runs scheduled workflows from the repository default branch; this does not change the local Windows `main` worktree. Then open repository **Settings → Secrets and variables → Actions** and add these repository secrets:

| Secret | Purpose |
|---|---|
| `API_FOOTBALL_KEY` | Current-squad API requests |
| `R2_ACCOUNT_ID` | Cloudflare account ID |
| `R2_BUCKET_NAME` | Private R2 bucket name |
| `R2_WRITE_ACCESS_KEY_ID` | R2 write-token access key |
| `R2_WRITE_SECRET_ACCESS_KEY` | R2 write-token secret |
| `NEON_DATABASE_URL` | Neon direct writer connection string |

The workflow runs daily at **02:15 UTC (07:45 India time)** once `cloud-deploy` is the repository default branch, and can also be started manually from the Actions tab. It uses the existing caps of 80 API requests and 100 successful image downloads per UTC day. Partial club mapping or a daily quota stop is saved and can resume on the next run; it is not treated as proof that all 36 clubs were mapped.

## 5. Configure Streamlit Community Cloud

Deploy the `cloud-deploy` branch, selecting `app.py` as the main file. In the app's **Advanced settings → Secrets**, enter TOML like this, replacing every placeholder:

```toml
APP_MODE = "cloud"
DATABASE_URL = "postgresql+psycopg2://bmi_app_readonly:URL_ENCODED_PASSWORD@YOUR-NEON-HOST-pooler/capstone?sslmode=require"

R2_ACCOUNT_ID = "YOUR_CLOUDFLARE_ACCOUNT_ID"
R2_BUCKET_NAME = "YOUR_PRIVATE_BUCKET_NAME"
R2_READ_ACCESS_KEY_ID = "YOUR_R2_READ_ONLY_ACCESS_KEY"
R2_READ_SECRET_ACCESS_KEY = "YOUR_R2_READ_ONLY_SECRET_KEY"

# Keep false until you have confirmed the right to display API-Football player images publicly.
ENABLE_API_FOOTBALL_IMAGE_DISPLAY = "false"
```

Use the exact pooled connection string supplied by Neon, with `sslmode=require`, and URL-encode any reserved characters in the password.

The app uses the read-only role for dashboard queries. The API-Football image-display switch is intentionally off by default. API-Football's terms say image assets may be subject to third-party rights and that publication may require permission from the relevant rights holders. Enable the switch only after confirming the necessary permissions for the intended public audience. Verified, exact Wikimedia aliases remain available as the fallback.

## 6. Local development remains local

Do not change `D:\Bundesliga_Match_Intelligence`, its `.env`, or its Docker Compose services for cloud deployment. The cloud worktree uses `APP_MODE=cloud` only through Streamlit secrets. Local `.env.example` explicitly defaults to `APP_MODE=local`.

Do not run `docker compose down -v` as part of cloud setup; it removes the local PostgreSQL volume. Do not run the historical ETL pipeline against Neon using the dashboard's read-only URL.

## 7. Smoke checks

From the cloud worktree, after installing the project requirements:

```powershell
python -m pytest -v
python -m compileall -q src app_pages scripts
```

After deployment, verify the Streamlit app can query Neon. The daily photo workflow can be started manually from GitHub Actions after all six repository secrets have been configured.
