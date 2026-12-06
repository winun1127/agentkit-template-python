from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

from agentkit_core.errors import AgentkitError
from agentkit_core.http import request_json
from agentkit_core.schemas import (
    AgentkitContext,
    EchoMessageInput,
    EchoMessageOutput,
    EchoMessageRequest,
    EchoMessageResponse,
)

T = TypeVar("T", bound=BaseModel)


def _parse_input(model: type[T], value: T | dict[str, Any]) -> T:
    try:
        return model.model_validate(value)
    except ValidationError as error:
        raise AgentkitError("INVALID_INPUT", _describe(error)) from error


def _describe(error: ValidationError) -> str:
    return "; ".join(
        f"{'.'.join(str(p) for p in e['loc']) or 'input'}: {e['msg']}" for e in error.errors()
    )


async def echo_message(
    input: EchoMessageInput | dict[str, Any], context: AgentkitContext
) -> EchoMessageOutput:
    """Example operation. Signature convention: ``(input, context) -> output``.

    - ``input`` is what the agent/user provides and is validated here.
    - ``context`` carries credentials and is resolved by the adapter.
    - No printing, prompts, env access or sys.exit in core.
    """
    parsed = _parse_input(EchoMessageInput, input)

    data = await request_json(
        client=context.http_client,
        url=f"{str(context.base_url).rstrip('/')}/anything",
        method="POST",
        api_key=context.api_key,
        body=EchoMessageRequest(message=parsed.message).model_dump(),
        response_model=EchoMessageResponse,
    )

    if data.json_ is None:
        raise AgentkitError("UNEXPECTED_RESPONSE", "Upstream did not echo the request body")

    return EchoMessageOutput(message=data.json_.message, url=data.url)
