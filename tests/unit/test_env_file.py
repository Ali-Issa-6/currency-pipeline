"""Tests for generating a local .env file from .env.example."""

import base64
from pathlib import Path

import pytest

from egp_pipeline.tools.env_file import create_env_file, fill_secrets, main

TEMPLATE = """# comment
AIRFLOW_UID=50000
AIRFLOW_JWT_SECRET=
AIRFLOW_FERNET_KEY=
"""


def test_fill_secrets_sets_empty_jwt_secret() -> None:
    lines = fill_secrets(TEMPLATE).splitlines()

    jwt = next(line for line in lines if line.startswith("AIRFLOW_JWT_SECRET="))
    assert len(jwt.removeprefix("AIRFLOW_JWT_SECRET=")) >= 32


def test_fill_secrets_sets_valid_fernet_key() -> None:
    lines = fill_secrets(TEMPLATE).splitlines()

    key = next(line for line in lines if line.startswith("AIRFLOW_FERNET_KEY="))
    raw = base64.urlsafe_b64decode(key.removeprefix("AIRFLOW_FERNET_KEY="))
    assert len(raw) == 32  # a Fernet key is 32 url-safe base64 bytes


def test_fill_secrets_keeps_other_lines_unchanged() -> None:
    lines = fill_secrets(TEMPLATE).splitlines()

    assert lines[0] == "# comment"
    assert lines[1] == "AIRFLOW_UID=50000"


def test_fill_secrets_keeps_values_already_set() -> None:
    result = fill_secrets("AIRFLOW_JWT_SECRET=mine\n")

    assert result == "AIRFLOW_JWT_SECRET=mine\n"


def test_fill_secrets_generates_different_values_each_call() -> None:
    assert fill_secrets(TEMPLATE) != fill_secrets(TEMPLATE)


def test_create_env_file_writes_filled_copy(tmp_path: Path) -> None:
    (tmp_path / ".env.example").write_text(TEMPLATE)

    created = create_env_file(tmp_path)

    assert created is True
    content = (tmp_path / ".env").read_text()
    assert "AIRFLOW_UID=50000" in content
    assert "AIRFLOW_JWT_SECRET=\n" not in content


def test_create_env_file_never_overwrites_existing_env(tmp_path: Path) -> None:
    (tmp_path / ".env.example").write_text(TEMPLATE)
    (tmp_path / ".env").write_text("KEEP=me\n")

    created = create_env_file(tmp_path)

    assert created is False
    assert (tmp_path / ".env").read_text() == "KEEP=me\n"


def test_main_creates_env_in_current_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / ".env.example").write_text(TEMPLATE)
    monkeypatch.chdir(tmp_path)

    assert main() == 0
    assert (tmp_path / ".env").exists()
    assert "Created .env" in capsys.readouterr().out

    assert main() == 0
    assert "left unchanged" in capsys.readouterr().out
