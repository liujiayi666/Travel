from pathlib import Path

import pytest
from pydantic_settings import SettingsConfigDict

from app.core.config import BACKEND_ENV_FILE, Settings


def make_settings_for_file(env_file: Path) -> Settings:
    class FileSettings(Settings):
        model_config = SettingsConfigDict(
            env_file=env_file,
            env_file_encoding="utf-8",
            extra="ignore",
            env_ignore_empty=True,
        )

    return FileSettings()


def test_development_uses_dotenv_instead_of_process_provider_environment(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "APP_ENV=development\nLLM_PROVIDER=gemini\nGEMINI_API_KEY=dotenv-secret\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("CONFIG_SOURCE", "dotenv")
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("LLM_PROVIDER", "deepseek")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "process-secret")

    config = make_settings_for_file(env_file)

    assert config.llm_provider == "gemini"
    assert config.deepseek_api_key is None
    assert config.gemini_api_key is not None
    assert config.configuration_source == "dotenv"


def test_test_and_production_use_process_environment_only(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "LLM_PROVIDER=deepseek\nDEEPSEEK_API_KEY=dotenv-secret\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("CONFIG_SOURCE", "environment")
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    monkeypatch.setenv("LLM_PROVIDER", "glm")
    monkeypatch.setenv("GLM_API_KEY", "process-secret")

    config = make_settings_for_file(env_file)

    assert config.app_env == "production"
    assert config.llm_provider == "glm"
    assert config.glm_api_key is not None
    assert config.deepseek_api_key is None
    assert config.configuration_source == "environment"
    assert config.dotenv_path is None


def test_backend_dotenv_path_is_independent_of_current_working_directory() -> None:
    assert BACKEND_ENV_FILE.is_absolute()
    assert BACKEND_ENV_FILE.name == ".env"
    assert BACKEND_ENV_FILE.parent.name == "backend"


def test_empty_fallback_provider_in_dotenv_is_none(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("LLM_FALLBACK_PROVIDER=\n", encoding="utf-8")
    monkeypatch.setenv("CONFIG_SOURCE", "dotenv")

    config = make_settings_for_file(env_file)

    assert config.llm_fallback_provider is None


def test_invalid_explicit_configuration_source_is_rejected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("CONFIG_SOURCE", "unknown")

    with pytest.raises(ValueError, match="CONFIG_SOURCE"):
        Settings()
