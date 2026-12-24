# Cloud deployment: Streamlit Community Cloud + Neon

This cloud worktree uses Neon PostgreSQL and Neon Object Storage. The local Windows Docker release remains separate on `main` and continues to use its own `.env` and local PostgreSQL.

## 1. Architecture and safety boundaries

- Streamlit Community Cloud reads analytical data from Neon PostgreSQL using the `dashboard_reader` pooled connection.
- Neon Object Storage holds current 2026/27 BL1 and BL2 player portraits in the private `player-portraits` bucket.
- GitHub Actions runs a short-lived daily worker. It uses a storage credential with `storage:read` + `storage:write`, calls the existing API-Football current-squad collector, saves images and resumable state to Neon Object Storage, and updates portrait metadata in Neon PostgreSQL.
- Streamlit uses a separate storage credential with `storage:read` only. It downloads private images on the server and caches the resulting data URI; no storage write credential is exposed to the dashboard.
- The ETL pipeline refuses to run whenever `APP_MODE=cloud`. Do not give the hosted dashboard database-owner credentials.

## 2. Neon PostgreSQL

The database has already been restored from `database/capstone_submission.dump` into database `capstone` on the `production` branch.

Use these two PostgreSQL connection strings:

- Streamlit: the pooled connection for role `dashboard_reader`. Put this in Streamlit secrets as `DATABASE_URL`.
- GitHub Actions: the direct, non-pooled connection for role `capstone_owner`. Put this in the GitHub repository secret `NEON_DATABASE_URL`.

Keep both strings private. Never commit them or place the owner connection in Streamlit secrets.

The SQL role `dashboard_reader` should have `CONNECT`, `USAGE` on schema `public`, and `SELECT` on current tables. Default privileges should grant `SELECT` on future tables created by `capstone_owner`.

## 3. Neon Object Storage credentials

The private bucket `player-portraits` has already been created on the same `production` branch. Do not create a second bucket.

Neon storage credentials are separate from PostgreSQL roles. Create two storage credentials from the Neon Console:

1. Open the project **Settings → Credentials** and choose **Create credential**.
2. Create `bmi-streamlit-photo-reader` with scope `storage:read` only. Copy its access key ID and secret access key when Neon shows them.
3. Create `bmi-github-photo-sync` with both scopes `storage:read` and `storage:write`. The worker must read existing images/state to resume and upload updated files.
4. Keep the branch S3 endpoint and region shown in **Connect → Storage**. The endpoint and region are the same for both credentials; the access key and secret differ.

Neon maps each credential's token ID to the S3 Access Key ID and its S3 secret to the Secret Access Key. Use the Storage tab's `.env`/Parameters view to identify `AWS_ENDPOINT_URL_S3` and `AWS_REGION`. Map them into the custom variable names below. Do not paste any secrets into chat or source files.

### Streamlit Community Cloud secrets

Deploy this repository's `cloud-deploy` branch with `app.py` as the entry point. In Streamlit Community Cloud → app **Settings → Secrets**, enter TOML with your actual values:

```toml
APP_MODE = "cloud"
DATABASE_URL = "postgresql+psycopg2://dashboard_reader:URL_ENCODED_PASSWORD@YOUR-NEON-POOLER-HOST/capstone?sslmode=require"

NEON_STORAGE_READ_ENDPOINT = "https://YOUR-BRANCH.storage.YOUR-CELL.ap-southeast-1.aws.neon.tech"
NEON_STORAGE_READ_REGION = "ap-southeast-1"
NEON_STORAGE_BUCKET = "player-portraits"
NEON_STORAGE_READ_ACCESS_KEY_ID = "YOUR_STORAGE_READ_TOKEN_ID"
NEON_STORAGE_READ_SECRET_ACCESS_KEY = "YOUR_STORAGE_READ_SECRET"

# Keep false until the rights to display the provider images are confirmed.
ENABLE_API_FOOTBALL_IMAGE_DISPLAY = "false"
```

Use the exact endpoint and region displayed by Neon; don't construct the endpoint yourself. URL-encode reserved characters in the database password. Do not put the direct owner database URL or storage write credential in Streamlit secrets.

## 4. GitHub Actions repository secrets

Push the `cloud-deploy` branch to GitHub. In repository **Settings → Secrets and variables → Actions**, add:

| Secret | Value |
|---|---|
| `API_FOOTBALL_KEY` | API-Football API key |
| `NEON_DATABASE_URL` | Direct (non-pooled) Neon PostgreSQL URL for `capstone_owner` |
| `NEON_STORAGE_ENDPOINT` | Exact branch S3 endpoint from Neon Connect → Storage |
| `NEON_STORAGE_REGION` | Exact region from Neon Connect → Storage |
| `NEON_STORAGE_BUCKET` | `player-portraits` |
| `NEON_STORAGE_WRITE_ACCESS_KEY_ID` | Access key ID from `bmi-github-photo-sync` |
| `NEON_STORAGE_WRITE_SECRET_ACCESS_KEY` | Secret access key from `bmi-github-photo-sync` |

The GitHub Actions credential must have both `storage:read` and `storage:write`, since the job restores prior state and images before uploading.

The workflow runs daily at **02:15 UTC (07:45 India time)** and can be started manually from the Actions tab. GitHub scheduled workflows run only from the repository's default branch. After publishing, set `cloud-deploy` as the repository default branch if you want the schedule to run. This does not change the local `main` worktree.

## 5. Portrait display and image rights

`ENABLE_API_FOOTBALL_IMAGE_DISPLAY` is `false` by default. Keep it false until the right to display the API-Football images to your dashboard audience has been confirmed. Verified, exact Wikimedia aliases remain the fallback. Never substitute an unrelated portrait.

## 6. Local project remains separate

Do not change `D:\Bundesliga_Match_Intelligence`, its `.env`, or its Docker services for this deployment. Do not run `docker compose down -v`; it deletes the local PostgreSQL volume.

## 7. Smoke checks

From `D:\Bundesliga_Match_Intelligence_Cloud`:

```powershell
python -m compileall -q src app_pages scripts
python -m pytest -v -m "not integration" -k "not test_all_sixteen_historical_seasons_have_raw_match_files"
```

After deploying, verify the Streamlit app can query Neon. Test Neon Object Storage with the read-only credential by loading a known portrait object after the first successful GitHub Actions sync.
