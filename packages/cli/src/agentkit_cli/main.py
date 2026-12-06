import asyncio
import json
from collections.abc import Callable
from functools import wraps
from typing import Annotated, Any

import typer
from pydantic import BaseModel

from agentkit_cli.config import CliConfig, read_config, resolve_context, write_config
from agentkit_core import echo_message, format_error

app = typer.Typer(
    name="agentkit",
    help="AgentKit CLI backed by agentkit-core",
    no_args_is_help=True,
    pretty_exceptions_enable=False,
)

_state = {"json": False}


@app.callback()
def main(
    json_output: Annotated[
        bool, typer.Option("--json", help="Print machine-readable JSON output")
    ] = False,
) -> None:
    _state["json"] = json_output


def emit(result: BaseModel | dict[str, Any], human: str) -> None:
    if _state["json"]:
        data = result.model_dump(mode="json") if isinstance(result, BaseModel) else result
        typer.echo(json.dumps(data))
    else:
        typer.echo(human)


def handle_errors(fn: Callable[..., None]) -> Callable[..., None]:
    """Errors go to stderr with exit code 1; JSON mode prints {ok: false, error}."""

    @wraps(fn)
    def wrapper(*args: Any, **kwargs: Any) -> None:
        try:
            fn(*args, **kwargs)
        except Exception as error:
            message = format_error(error)
            output = json.dumps({"ok": False, "error": message}) if _state["json"] else message
            typer.echo(output, err=True)
            raise typer.Exit(1) from error

    return wrapper


@app.command()
@handle_errors
def init(
    api_key: Annotated[str, typer.Option("--api-key", help="API key for the upstream service")],
    base_url: Annotated[
        str | None, typer.Option("--base-url", help="Override the upstream API base URL")
    ] = None,
) -> None:
    """Configure AgentKit CLI local settings."""
    current = read_config()
    path = write_config(
        CliConfig.model_validate({"api_key": api_key, "base_url": base_url or current.base_url})
    )
    emit({"ok": True, "configPath": str(path)}, f"Saved AgentKit CLI config to {path}")


# One command per core operation. Keep commands thin:
# parse args -> resolve credentials -> call core -> print.
@app.command()
@handle_errors
def echo(message: Annotated[str, typer.Argument(help="Message text to echo")]) -> None:
    """Echo a message through the upstream API."""
    result = asyncio.run(echo_message({"message": message}, resolve_context()))
    emit(result, f"Echoed: {result.message}")


if __name__ == "__main__":
    app()
