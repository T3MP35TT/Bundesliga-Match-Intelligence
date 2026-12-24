"""Deployment contract checks for the current local and hosted project layout."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_compose_defines_postgres_and_streamlit_dashboard():
    compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    assert "  db:" in compose
    assert "  dashboard:" in compose
    assert "pgdata:/var/lib/postgresql/data" in compose
    assert "condition: service_healthy" in compose
    assert '"5432:5432"' in compose or "${POSTGRES_PORT:-5432}:5432" in compose


def test_dashboard_entrypoint_and_container_definition_exist():
    assert (ROOT / "app.py").is_file()
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8").lower()
    assert "streamlit" in dockerfile
    assert "app.py" in dockerfile


def test_local_and_hosted_deployment_profiles_are_documented():
    guide = (ROOT / "docs" / "architecture_and_deployment.md").read_text(encoding="utf-8")
    for phrase in ("Local:", "Cloud:", "Neon", "dashboard_reader", "APP_MODE=cloud"):
        assert phrase.casefold() in guide.casefold()


def test_environment_template_and_secret_exclusions_are_present():
    assert (ROOT / ".env.example").is_file()
    gitignore = (ROOT / ".gitignore").read_text(encoding="utf-8").lower()
    assert ".env" in gitignore
    assert "!.env.example" in gitignore or "!.env.example" in gitignore.replace(" ", "")


def test_optional_player_image_worker_has_a_real_entrypoint():
    compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    worker = ROOT / "scripts" / "daily_player_image_worker.py"
    assert "player-image-collector:" in compose
    assert "scripts/daily_player_image_worker.py" in compose
    assert worker.is_file()
