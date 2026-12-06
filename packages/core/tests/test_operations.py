import json
from collections.abc import Callable

import httpx
import pytest

from agentkit_core import AgentkitContext, AgentkitError, EchoMessageOutput, echo_message

Handler = Callable[[httpx.Request], httpx.Response]


def make_context(handler: Handler, api_key: str = "test-key") -> AgentkitContext:
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return AgentkitContext.model_validate(
        {"api_key": api_key, "base_url": "https://example.test", "http_client": client}
    )


@pytest.mark.anyio
async def test_sends_message_with_api_key() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(
            200, json={"json": json.loads(request.content), "url": str(request.url)}
        )

    result = await echo_message({"message": "hello"}, make_context(handler))

    assert result == EchoMessageOutput(message="hello", url="https://example.test/anything")
    assert len(seen) == 1
    assert seen[0].headers["authorization"] == "Bearer test-key"


@pytest.mark.anyio
async def test_rejects_empty_input_without_calling_upstream() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={})

    with pytest.raises(AgentkitError) as error:
        await echo_message({"message": ""}, make_context(handler))

    assert error.value.code == "INVALID_INPUT"
    assert seen == []


def test_rejects_missing_api_key() -> None:
    with pytest.raises(ValueError, match="api_key"):
        AgentkitContext(api_key="")


@pytest.mark.anyio
async def test_maps_non_2xx_to_upstream_error() -> None:
    context = make_context(lambda _: httpx.Response(401, text="nope"))

    with pytest.raises(AgentkitError) as error:
        await echo_message({"message": "hi"}, context)

    assert error.value.code == "UPSTREAM_ERROR"
    assert error.value.status == 401


@pytest.mark.anyio
async def test_maps_malformed_response_to_unexpected_response() -> None:
    context = make_context(lambda _: httpx.Response(200, json={"unexpected": True}))

    with pytest.raises(AgentkitError) as error:
        await echo_message({"message": "hi"}, context)

    assert error.value.code == "UNEXPECTED_RESPONSE"
