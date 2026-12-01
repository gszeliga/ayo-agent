import logging
from pathlib import Path

import psycopg
import pytest
from alembic import command
from fastapi import FastAPI
from fastapi.testclient import TestClient

from ayo_copilot import app as app_module
from ayo_copilot.app import StartupError, create_app
from ayo_copilot.config import Settings
from ayo_copilot.conversation import prompt_files
from ayo_copilot.db.schema import SCHEMA_REVISIONS
from ayo_copilot.llm import LLMConfigError, Message
from ayo_copilot.llm.openrouter import OpenRouterProvider
from tests.integration.support import alembic_config

pytestmark = pytest.mark.integration


def make_settings(database_url: str, **overrides: object) -> Settings:
    values: dict[str, object] = {
        "database_url": database_url,
        # testcontainers may report a Docker host other than localhost.
        "allow_remote_database": True,
        "admin_api_key": "test-admin-key",
        "embedding_provider": "fake",
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)


def start(app: FastAPI) -> None:
    """Run the app's startup and shutdown."""
    with TestClient(app):
        pass


@pytest.fixture(autouse=True)
def short_pool_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(app_module, "POOL_OPEN_TIMEOUT_SECONDS", 2.0)


def test_startup_opens_the_pool_and_shutdown_closes_it(migrated_database_url: str) -> None:
    settings = make_settings(migrated_database_url)

    with TestClient(create_app(settings)) as client:
        pool = client.app_state["pool"]
        assert client.app_state["settings"] is settings
        with pool.connection() as conn:
            assert conn.execute("select 1").fetchone() == (1,)
        assert client.get("/health").status_code == 200

    assert pool.closed


def test_startup_fails_when_dimensions_differ(migrated_database_url: str) -> None:
    app = create_app(make_settings(migrated_database_url, embedding_dimensions=512))

    with pytest.raises(StartupError, match=r"vector\(1024\).*EMBEDDING_DIMENSIONS=512"):
        start(app)


def test_startup_fails_clearly_without_the_vector_extension(
    scratch_database_url: str, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.WARNING, logger="psycopg")
    app = create_app(make_settings(scratch_database_url))

    with pytest.raises(StartupError, match="alembic upgrade head"):
        start(app)
    assert "vector type not found" in caplog.text


def test_startup_fails_clearly_without_the_chunks_table(scratch_database_url: str) -> None:
    with psycopg.connect(scratch_database_url, autocommit=True) as conn:
        conn.execute("create extension vector")
    app = create_app(make_settings(scratch_database_url))

    with pytest.raises(StartupError, match="table chunks not found"):
        start(app)


def test_startup_applies_the_db_log_level(migrated_database_url: str) -> None:
    psycopg_logger = logging.getLogger("psycopg")
    previous = psycopg_logger.level
    try:
        with TestClient(create_app(make_settings(migrated_database_url, db_log_level="INFO"))):
            assert psycopg_logger.level == logging.INFO
    finally:
        psycopg_logger.setLevel(previous)


def test_startup_warns_about_the_fake_embedder(
    migrated_database_url: str, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger="ayo_copilot")

    start(create_app(make_settings(migrated_database_url)))

    [record] = [r for r in caplog.records if r.getMessage().startswith("embedder:")]
    assert record.levelno == logging.WARNING
    assert record.getMessage().startswith("embedder: fake")
    assert "dimensions=1024" in record.getMessage()


def test_startup_logs_the_voyage_embedder_without_the_key(
    migrated_database_url: str, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    settings = make_settings(
        migrated_database_url,
        embedding_provider="voyage",
        voyage_api_key="pa-test-secret-key",
        embedding_batch_size=64,
        embedding_batch_max_tokens=8000,
        embedding_requests_per_minute=3,
        embedding_tokens_per_minute=9000,
    )

    # Building the client makes no request, so this never reaches Voyage.
    start(create_app(settings))

    [record] = [r for r in caplog.records if r.getMessage().startswith("embedder:")]
    assert record.levelno == logging.INFO
    assert record.getMessage() == (
        "embedder: voyage model=voyage-4 dimensions=1024 batch_size=64"
        " batch_max_tokens=8000 requests_per_minute=3 tokens_per_minute=9000 base_url=https://api.voyageai.com/v1"
    )
    assert "pa-test-secret-key" not in caplog.text


def test_startup_without_an_openrouter_key(
    migrated_database_url: str,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    caplog.set_level(logging.INFO, logger="ayo_copilot")
    settings = make_settings(migrated_database_url)
    assert settings.openrouter_api_key is None

    with TestClient(create_app(settings)) as client:
        llm = client.app_state["llm"]
        assert isinstance(llm, OpenRouterProvider)
        assert client.get("/health").status_code == 200
        with pytest.raises(LLMConfigError):
            llm.complete(system="s", messages=[Message(role="user", content="Hola")])

    assert llm._client.is_closed
    [record] = [r for r in caplog.records if r.getMessage().startswith("llm:")]
    assert record.levelno == logging.INFO
    assert record.getMessage().endswith("key=missing")


def test_startup_logs_the_llm_provider_without_the_key(
    migrated_database_url: str, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    settings = make_settings(
        migrated_database_url,
        openrouter_api_key="sk-or-v1-startup-secret",
        llm_model="qwen/qwen3-32b",
    )

    # Building the provider makes no request, so this never reaches OpenRouter.
    start(create_app(settings))

    [record] = [r for r in caplog.records if r.getMessage().startswith("llm:")]
    assert record.getMessage() == (
        "llm: openrouter model=qwen/qwen3-32b data_collection=deny zdr=false"
        " reasoning_effort=default temperature=0.2 key=set"
    )
    assert "sk-or-v1-startup-secret" not in caplog.text


def test_startup_loads_the_prompts_and_logs_their_version(
    migrated_database_url: str, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger="ayo_copilot.app")
    settings = make_settings(migrated_database_url, prompts_version="draft-7")

    with TestClient(create_app(settings)) as client:
        prompts = client.app_state["prompts"]

    assert set(prompts.phases) == {"understand", "challenge", "analyse", "action", "followup"}
    assert f"prompts: version=draft-7 files=8 sha256={prompts.sha256[:12]}" in caplog.text
    assert "copiloto" not in caplog.text


def test_startup_fails_on_a_broken_prompt_file(
    migrated_database_url: str, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    (tmp_path / "base.md").write_text("Base.", encoding="utf-8")
    monkeypatch.setattr(prompt_files, "PROMPTS_DIR", tmp_path)
    app = create_app(make_settings(migrated_database_url))

    with pytest.raises(StartupError, match=r"prompts: prompt file understand\.md is missing"):
        start(app)


def _schema_lines(caplog: pytest.LogCaptureFixture) -> list[tuple[int, str]]:
    return [
        (record.levelno, record.getMessage())
        for record in caplog.records
        if record.name == "ayo_copilot.app" and record.getMessage().startswith("database schema")
    ]


def test_startup_logs_a_current_schema(
    migrated_database_url: str, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger="ayo_copilot.app")

    start(create_app(make_settings(migrated_database_url)))

    assert _schema_lines(caplog) == [
        (logging.INFO, f"database schema: revision {SCHEMA_REVISIONS[-1]} (current)")
    ]


def test_startup_warns_about_an_outdated_schema_and_still_starts(
    scratch_database_url: str, caplog: pytest.LogCaptureFixture
) -> None:
    command.upgrade(alembic_config(scratch_database_url), SCHEMA_REVISIONS[-2])
    caplog.set_level(logging.INFO, logger="ayo_copilot.app")

    with TestClient(create_app(make_settings(scratch_database_url))) as client:
        assert client.get("/health").status_code == 200

    [(level, message)] = _schema_lines(caplog)
    assert level == logging.WARNING
    assert f"revision {SCHEMA_REVISIONS[-2]}, outdated" in message


def test_startup_warns_about_an_unknown_revision(
    scratch_database_url: str, caplog: pytest.LogCaptureFixture
) -> None:
    command.upgrade(alembic_config(scratch_database_url), "head")
    with psycopg.connect(scratch_database_url, autocommit=True) as conn:
        conn.execute("update alembic_version set version_num = '9999'")
    caplog.set_level(logging.INFO, logger="ayo_copilot.app")

    start(create_app(make_settings(scratch_database_url)))

    [(level, message)] = _schema_lines(caplog)
    assert level == logging.WARNING
    assert "revision 9999 unknown to this code" in message


def test_startup_warns_without_an_alembic_version_table(
    scratch_database_url: str, caplog: pytest.LogCaptureFixture
) -> None:
    command.upgrade(alembic_config(scratch_database_url), "head")
    with psycopg.connect(scratch_database_url, autocommit=True) as conn:
        conn.execute("drop table alembic_version")
    caplog.set_level(logging.INFO, logger="ayo_copilot.app")

    start(create_app(make_settings(scratch_database_url)))

    [(level, message)] = _schema_lines(caplog)
    assert level == logging.WARNING
    assert "no Alembic revision recorded" in message
