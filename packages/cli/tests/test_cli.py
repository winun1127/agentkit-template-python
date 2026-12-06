import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from agentkit_cli.main import app

runner = CliRunner()


@pytest.fixture(autouse=True)
def isolated_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("AGENTKIT_CONFIG_DIR", str(tmp_path))
    monkeypatch.delenv("AGENTKIT_API_KEY", raising=False)
    monkeypatch.delenv("AGENTKIT_BASE_URL", raising=False)
    return tmp_path


def test_echo_without_credentials_fails_with_json_error() -> None:
    result = runner.invoke(app, ["--json", "echo", "hi"])

    assert result.exit_code == 1
    error = json.loads(result.stderr)
    assert error["ok"] is False
    assert error["error"].startswith("[MISSING_CREDENTIALS]")


def test_init_writes_config(isolated_config: Path) -> None:
    result = runner.invoke(app, ["--json", "init", "--api-key", "test-key"])

    assert result.exit_code == 0, result.output
    saved = json.loads((isolated_config / "config.json").read_text())
    assert saved == {"api_key": "test-key"}
    assert json.loads(result.stdout)["ok"] is True
