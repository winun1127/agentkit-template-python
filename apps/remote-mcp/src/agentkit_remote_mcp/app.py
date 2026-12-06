"""Remote MCP over Streamable HTTP, protected by Clerk OAuth.

Routes (same as the Node template):
  GET  /health
  GET  /.well-known/oauth-protected-resource/{api_key}/mcp
  POST /{api_key}/mcp   (Bearer token required; GET/DELETE -> 405)

The upstream API key travels in the URL path so URL-only MCP clients can
connect; it is handed to tools via request state and never appears in a tool's
parameters.
"""

import contextlib
import os
from collections.abc import AsyncGenerator
from typing import Annotated, Any

import uvicorn
from mcp.server.auth.provider import TokenVerifier
from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field
from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route
from starlette.types import ASGIApp, Receive, Scope, Send

from agentkit_core import (
    AgentkitContext,
    AgentkitError,
    EchoMessageOutput,
    echo_message,
    format_error,
)
from agentkit_remote_mcp.clerk import ClerkTokenVerifier, protected_resource_metadata

API_KEY_STATE = "agentkit_api_key"


def build_mcp_server(base_url: str | None = None) -> MCPServer:
    mcp = MCPServer(name="agentkit-remote", version="0.1.0")

    def resolve_context(ctx: Context) -> AgentkitContext:
        request = ctx.request_context.request
        api_key = getattr(getattr(request, "state", None), API_KEY_STATE, None)
        if not api_key:
            raise AgentkitError("MISSING_CREDENTIALS", "API key missing from the request URL.")
        values: dict[str, object] = {"api_key": api_key}
        if base_url:
            values["base_url"] = base_url
        return AgentkitContext.model_validate(values)

    # One tool per core operation. Keep registration explicit.
    @mcp.tool(
        name="echo",
        title="Echo",
        description="Echo a message through the upstream API and return what it received.",
        annotations=ToolAnnotations(read_only_hint=True, open_world_hint=True),
    )
    async def echo(  # pyright: ignore[reportUnusedFunction]
        message: Annotated[str, Field(min_length=1, description="Text to echo back")],
        ctx: Context,
    ) -> EchoMessageOutput:
        try:
            return await echo_message({"message": message}, resolve_context(ctx))
        except AgentkitError as error:
            raise ToolError(format_error(error)) from error

    return mcp


class McpEndpoint:
    """ASGI endpoint for /{api_key}/mcp: authenticate, then forward to the MCP app."""

    def __init__(self, *, mcp_app: Any, verifier: TokenVerifier) -> None:
        self._mcp_app = mcp_app
        self._verifier = verifier

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        request = Request(scope, receive)
        api_key: str = request.path_params["api_key"]

        if request.method != "POST":
            # Stateless server: no SSE stream or session teardown.
            await JSONResponse({"error": "Method not allowed"}, 405)(scope, receive, send)
            return

        auth = request.headers.get("authorization", "")
        token = auth.removeprefix("Bearer ") if auth.startswith("Bearer ") else None
        if token is None or await self._verifier.verify_token(token) is None:
            await unauthorized(request, api_key)(scope, receive, send)
            return

        inner = dict(scope)
        inner["path"] = "/mcp"
        inner["raw_path"] = b"/mcp"
        inner["state"] = {**scope.get("state", {}), API_KEY_STATE: api_key}
        await self._mcp_app(inner, receive, send)


def metadata_url(request: Request, api_key: str) -> str:
    return str(request.url_for("protected_resource_metadata", api_key=api_key))


def unauthorized(request: Request, api_key: str) -> Response:
    return JSONResponse(
        {"error": "Unauthorized"},
        401,
        headers={
            "WWW-Authenticate": f'Bearer resource_metadata="{metadata_url(request, api_key)}"'
        },
    )


class ForwardedHostMiddleware:
    """Use X-Forwarded-Host as Host so generated URLs (resource metadata,
    WWW-Authenticate) carry the public hostname behind a platform proxy.
    uvicorn's proxy_headers already handles X-Forwarded-Proto."""

    def __init__(self, app: ASGIApp) -> None:
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            headers: list[tuple[bytes, bytes]] = scope["headers"]
            forwarded = next((v for k, v in headers if k == b"x-forwarded-host"), None)
            if forwarded:
                host = forwarded.split(b",")[0].strip()
                scope = {
                    **scope,
                    "headers": [(k, v) for k, v in headers if k != b"host"] + [(b"host", host)],
                }
        await self._app(scope, receive, send)


def create_app(*, verifier: TokenVerifier, issuer: str, base_url: str | None = None) -> Starlette:
    mcp = build_mcp_server(base_url)
    # host != localhost disables the SDK's DNS-rebinding guard, which would
    # otherwise reject requests that arrive through a public hostname.
    mcp_app = mcp.streamable_http_app(
        streamable_http_path="/mcp", stateless_http=True, json_response=True, host="0.0.0.0"
    )

    async def health(_: Request) -> Response:
        return JSONResponse({"ok": True})

    async def resource_metadata(request: Request) -> Response:
        api_key = request.path_params["api_key"]
        resource = str(request.url_for("mcp", api_key=api_key))
        return JSONResponse(protected_resource_metadata(issuer=issuer, resource_url=resource))

    async def not_found(_: Request, __: Exception) -> Response:
        return JSONResponse({"error": "Not found"}, 404)

    @contextlib.asynccontextmanager
    async def lifespan(_: Starlette) -> AsyncGenerator[None]:
        async with mcp.session_manager.run():
            yield

    return Starlette(
        routes=[
            Route("/health", health, methods=["GET"]),
            Route(
                "/.well-known/oauth-protected-resource/{api_key}/mcp",
                resource_metadata,
                methods=["GET"],
                name="protected_resource_metadata",
            ),
            Route("/{api_key}/mcp", McpEndpoint(mcp_app=mcp_app, verifier=verifier), name="mcp"),
        ],
        exception_handlers={404: not_found},
        middleware=[Middleware(ForwardedHostMiddleware)],
        lifespan=lifespan,
    )


def create_app_from_env() -> Starlette:
    publishable_key = os.environ.get("CLERK_PUBLISHABLE_KEY")
    secret_key = os.environ.get("CLERK_SECRET_KEY")

    if not publishable_key:
        raise RuntimeError("CLERK_PUBLISHABLE_KEY environment variable is required")
    if not secret_key:
        raise RuntimeError("CLERK_SECRET_KEY environment variable is required")

    verifier = ClerkTokenVerifier(publishable_key=publishable_key, secret_key=secret_key)
    return create_app(
        verifier=verifier,
        issuer=verifier.issuer,
        base_url=os.environ.get("AGENTKIT_BASE_URL") or None,
    )


def main() -> None:
    uvicorn.run(
        create_app_from_env(),
        host=os.environ.get("HOST", "0.0.0.0"),
        port=int(os.environ.get("PORT", "3000")),
        # Honour X-Forwarded-Proto/Host from the platform proxy (Railway, Fly, ...).
        proxy_headers=True,
        forwarded_allow_ips="*",
    )


if __name__ == "__main__":
    main()
