BUNDESLIGA MATCH INTELLIGENCE — CLOUD DEPLOYMENT PATCH V1

TARGET
Apply this patch ONLY to:
  D:\Bundesliga_Match_Intelligence_Cloud

It is based on the local baseline commit:
  6512eb3 Stabilize Bundesliga Match Intelligence local release

DO NOT extract this patch into D:\Bundesliga_Match_Intelligence.
The local main worktree and its .env/Docker database are not part of this patch.

WHAT IT ADDS
- Streamlit Community Cloud secrets support with explicit APP_MODE=cloud.
- Shared SQLAlchemy engine and small connection pool for Neon pooled connections.
- A hard guard preventing the ETL pipeline from writing in cloud mode.
- Current-squad portrait metadata tables in Neon.
- A one-shot GitHub Actions worker that restores cache state from private R2,
  runs the existing BL1 + BL2 current-squad collector, saves images/state to R2,
  and updates portrait metadata in Neon.
- Private R2 image reads from the dashboard, with API-Football image display
  disabled by default pending image-rights confirmation.
- Cloud deployment instructions and targeted tests.
- Removal of the permanent player-image-collector service from this cloud
  worktree's docker-compose.yml. The local main branch is unchanged.

APPLY
From PowerShell:

  Expand-Archive -LiteralPath ".\Bundesliga_Cloud_Deployment_Patch_V1.zip" -DestinationPath "D:\Bundesliga_Match_Intelligence_Cloud" -Force
  Set-Location "D:\Bundesliga_Match_Intelligence_Cloud"
  git status --short

VALIDATE
Use your existing Python environment for the initial checks:

  python -m compileall -q src app_pages scripts
  python -m pytest -v

The cloud deployment setup is documented in:
  docs\cloud_deployment.md

IMPORTANT
- Do not copy .env or .streamlit\secrets.toml into Git.
- Do not configure the Streamlit app with the Neon writer URL. Use a read-only
  Neon pooled connection for Streamlit and a separate direct writer URL only
  for the GitHub Actions secret NEON_DATABASE_URL.
- GitHub scheduled workflows run only from the repository default branch.
  After pushing cloud-deploy, set cloud-deploy as the GitHub default branch if
  you want its 02:15 UTC daily schedule to run. This does not modify local main.
- ENABLE_API_FOOTBALL_IMAGE_DISPLAY is false by default. Enable only after
  confirming rights to display API-Football player images to the app audience.
