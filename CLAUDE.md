# AgentKit (Python) — agent instructions

uv workspace that ships one Python core as three agent-facing interfaces: CLI, local MCP (stdio), remote MCP (Streamable HTTP + Clerk OAuth), plus a Skill. Python twin of the Node `agentkit-template`.

## Layout and dependency direction

```text
packages/core      agentkit-core        src/agentkit_core        schemas, operations, errors, http helper
packages/cli       agentkit             src/agentkit_cli         Typer adapter        -> core
packages/mcp       agentkit-mcp         src/agentkit_mcp         MCP stdio adapter    -> core
apps/remote-mcp    agentkit-remote-mcp  src/agentkit_remote_mcp  Starlette + MCP HTTP -> core (deployed, never published)
skills/agentkit    SKILL.md: when/how agents use MCP vs CLI (docs only)
scripts/           rename.py (one-time placeholder rename), check.py (all CI checks)
```

Never import an adapter from core, or one adapter from another.

## Rules

- **Business logic lives only in `agentkit_core`.** Adapters: resolve credentials -> call core -> format output.
- Core has no `print`, prompts, `os.environ`, `sys.exit`, Typer or MCP SDK imports.
- Operations are `async def op(input: <Op>Input | dict, context: AgentkitContext) -> <Op>Output`.
- Every operation has four pydantic models in `schemas.py`: `<Op>Input`, `<Op>Request`, `<Op>Response`, `<Op>Output`. Validate upstream responses; never trust them.
- Raise `AgentkitError(code, message)` from `errors.py`, not bare exceptions. Adapters render with `format_error`.
- **Credentials never appear as MCP tool parameters.** Sources: CLI = `AGENTKIT_*` env, then `~/.config/agentkit/config.json` (`AGENTKIT_CONFIG_DIR` overrides the dir); local MCP = client env block; remote MCP = request URL path, behind Clerk OAuth, passed to tools via `request.state`.
- Registration is explicit: one Typer command and one `@mcp.tool` per operation in each adapter. Do not add a generic registry.
- MCP tools: parameters mirror `<Op>Input` fields (`Annotated[..., Field(...)]`), return the `<Op>Output` model (gives `structuredContent` + `outputSchema`), set `ToolAnnotations`, and convert `AgentkitError` to `ToolError`.
- This repo uses **mcp 2.x**: `from mcp.server.mcpserver import MCPServer, Context` (FastMCP was renamed). Do not copy 1.x snippets.
- CLI supports global `--json`; errors go to stderr with exit code 1.
- Tests never hit the network: inject `httpx.AsyncClient(transport=httpx.MockTransport(...))` through `AgentkitContext.http_client`. Async tests use `@pytest.mark.anyio`.
- pyright runs in strict mode; keep it at 0 errors.

## Adding an operation

1. Models in `packages/core/src/agentkit_core/schemas.py`.
2. Function in `operations.py`, exported from `__init__.py`.
3. Tests in `packages/core/tests/` with `MockTransport`.
4. CLI command in `packages/cli/src/agentkit_cli/main.py`.
5. Tool in `packages/mcp/src/agentkit_mcp/server.py` and `apps/remote-mcp/src/agentkit_remote_mcp/app.py`.
6. Section in `skills/agentkit/SKILL.md`.
7. README usage/verification commands.

## Commands

```bash
uv sync
uv run scripts/check.py        # ruff format --check, ruff check, pyright, pytest
uv run ruff format .           # fix formatting
uv run agentkit --json echo hi
uv run agentkit-mcp
uv run agentkit-remote-mcp
uv build --all-packages
```

Run `uv run scripts/check.py` before reporting work complete.
