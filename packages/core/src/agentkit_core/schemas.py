from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field, HttpUrl

# ---------------------------------------------------------------------------
# Context: credentials and runtime settings.
# Never part of an MCP tool's input. Each adapter resolves it from its own
# source (CLI config file, MCP client env, remote request URL behind OAuth).
# ---------------------------------------------------------------------------

DEFAULT_BASE_URL = "https://httpbin.org"


class AgentkitContext(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True, frozen=True)

    api_key: str = Field(min_length=1)
    base_url: HttpUrl = HttpUrl(DEFAULT_BASE_URL)
    # Injectable client for tests (httpx.MockTransport) or custom transports.
    http_client: httpx.AsyncClient | None = Field(default=None, exclude=True, repr=False)


# ---------------------------------------------------------------------------
# Operation: echo_message (example - replace with your own operations)
# Pattern per operation:
#   <Op>Input     -> what the agent / user provides
#   <Op>Request   -> upstream API request body
#   <Op>Response  -> upstream API response (validated, never trusted)
#   <Op>Output    -> what adapters return (MCP structuredContent / CLI JSON)
# ---------------------------------------------------------------------------


class EchoMessageInput(BaseModel):
    message: str = Field(min_length=1, description="Text to echo back")


class EchoMessageRequest(BaseModel):
    message: str = Field(min_length=1)


class _EchoedJson(BaseModel):
    message: str


class EchoMessageResponse(BaseModel):
    json_: _EchoedJson | None = Field(alias="json")
    url: str


class EchoMessageOutput(BaseModel):
    ok: Literal[True] = True
    message: str
    url: str
