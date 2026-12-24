from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_cloud_portrait_schema_and_neon_storage_sync_are_present():
    schema = (ROOT / "sql" / "05_player_portraits.sql").read_text(encoding="utf-8").lower()
    sync = (ROOT / "scripts" / "sync_player_images_neon.py").read_text(encoding="utf-8")
    assert "create table if not exists player_portrait" in schema
    assert "create table if not exists player_portrait_alias" in schema
    assert "_state/" in sync
    assert "players/" in sync
    assert "NEON_DATABASE_URL" in sync
    assert "NEON_STORAGE_WRITE_ENDPOINT" in sync
    assert 'addressing_style": "path"' in sync


def test_cloud_portrait_display_is_opt_in_and_uses_neon_read_credential():
    source = (ROOT / "app_pages" / "cloud_player_photos.py").read_text(encoding="utf-8")
    assert 'ENABLE_API_FOOTBALL_IMAGE_DISPLAY' in source
    assert 'NEON_STORAGE_READ_ACCESS_KEY_ID' in source
    assert 'NEON_STORAGE_READ_SECRET_ACCESS_KEY' in source
    assert 'get_object(' in source
    assert 'st.cache_data' in source


def test_cloud_dashboard_uses_shared_engine_and_etl_write_guard():
    common = (ROOT / "app_pages" / "common.py").read_text(encoding="utf-8")
    pipeline = (ROOT / "src" / "pipeline.py").read_text(encoding="utf-8")
    assert "from src.database.connection import get_engine" in common
    assert 'if APP_MODE == "cloud":' in pipeline
    assert "hosted cloud application is read-only" in pipeline


def test_daily_photo_workflow_is_manual_and_scheduled_with_neon_storage():
    workflow = (ROOT / ".github" / "workflows" / "daily-player-photos.yml").read_text(encoding="utf-8")
    assert "schedule:" in workflow
    assert "workflow_dispatch:" in workflow
    assert "NEON_STORAGE_WRITE_ACCESS_KEY_ID" in workflow
    assert "python scripts/sync_player_images_neon.py" in workflow
    assert "R2_" not in workflow


def test_cloud_compose_does_not_define_a_permanent_image_collector():
    compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    assert "player-image-collector:" not in compose
