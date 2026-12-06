import os
from typing import Annotated

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from agentkit_core import (
    AgentkitContext,
    AgentkitError,
    EchoMessageOutput,
    echo_message,
    format_error,
)

mcp = MCPServer(name="agentkit-local", version="0.1.0")


# Local MCP credentials come from the MCP client's env block (.mcp.json).
# Never put credentials in a tool's parameters.
def resolve_context() -> AgentkitContext:
    api_key = os.environ.get("AGENTKIT_API_KEY")
    base_url = os.environ.get("AGENTKIT_BASE_URL")

    if not api_key:
        raise AgentkitError(
            "MISSING_CREDENTIALS",
            "AGENTKIT_API_KEY is required. Configure it in your MCP client environment.",
        )

    values: dict[str, object] = {"api_key": api_key}
    if base_url:
        values["base_url"] = base_url
    return AgentkitContext.model_validate(values)


# One tool per core operation. Keep registration explicit.
# Parameters mirror the core <Op>Input model; core validates again.
# Returning the pydantic output model yields structuredContent + outputSchema.
@mcp.tool(
    name="echo",
    title="Echo",
    description="Echo a message through the upstream API and return what it received.",
    annotations=ToolAnnotations(read_only_hint=True, open_world_hint=True),
)
async def echo(
    message: Annotated[str, Field(min_length=1, description="Text to echo back")],
) -> EchoMessageOutput:
    try:
        return await echo_message({"message": message}, resolve_context())
    except AgentkitError as error:
        # ToolError -> isError result with this message, visible to the model.
        raise ToolError(format_error(error)) from error


def main() -> None:
    mcp.run("stdio")


if __name__ == "__main__":
    main()
