import json
import os
from pathlib import Path

from pydantic import BaseModel, Field, HttpUrl

from agentkit_core import AgentkitContext, AgentkitError


class CliConfig(BaseModel):
    api_key: str | None = Field(default=None, min_length=1)
    base_url: HttpUrl | None = None


def config_path() -> Path:
    # AGENTKIT_CONFIG_DIR lets tests and CI point at an isolated directory.
    base = os.environ.get("AGENTKIT_CONFIG_DIR") or Path.home() / ".config" / "agentkit"
    return Path(base) / "config.json"


def read_config() -> CliConfig:
    path = config_path()
    if not path.exists():
        return CliConfig()
    return CliConfig.model_validate_json(path.read_text(encoding="utf-8"))


def write_config(config: CliConfig) -> Path:
    path = config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    data = config.model_dump(mode="json", exclude_none=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    path.chmod(0o600)
    return path


def resolve_context() -> AgentkitContext:
    """Credential resolution for the CLI: env var overrides the persisted config.
    Keep this order consistent across projects so CI/scripts can inject secrets."""
    config = read_config()
    api_key = os.environ.get("AGENTKIT_API_KEY") or config.api_key
    base_url = os.environ.get("AGENTKIT_BASE_URL") or config.base_url

    if not api_key:
        raise AgentkitError(
            "MISSING_CREDENTIALS",
            "API key is required. Run `agentkit init --api-key <key>` or set AGENTKIT_API_KEY.",
        )

    values: dict[str, object] = {"api_key": api_key}
    if base_url:
        values["base_url"] = str(base_url)
    return AgentkitContext.model_validate(values)
