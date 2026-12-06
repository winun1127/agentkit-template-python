from typing import Any, Literal, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from agentkit_core.errors import AgentkitError

T = TypeVar("T", bound=BaseModel)
DEFAULT_TIMEOUT_SECONDS = 30.0
Method = Literal["GET", "POST", "PUT", "PATCH", "DELETE"]


async def request_json(
    *,
    client: httpx.AsyncClient | None,
    url: str,
    response_model: type[T],
    method: Method = "GET",
    api_key: str | None = None,
    body: Any = None,
) -> T:
    """Minimal JSON HTTP helper: sends a request, validates the response with
    pydantic, and converts failures into AgentkitError. Keep upstream-specific
    logic in operations.py, not here."""
    headers = {"accept": "application/json"}
    if api_key:
        headers["authorization"] = f"Bearer {api_key}"

    owns_client = client is None
    # Timeouts live on the client: inject one via AgentkitContext.http_client to change it.
    http = client or httpx.AsyncClient(timeout=DEFAULT_TIMEOUT_SECONDS)

    try:
        response = await http.request(method, url, headers=headers, json=body)
    except httpx.HTTPError as error:
        raise AgentkitError("UPSTREAM_ERROR", f"Network request failed: {error}") from error
    finally:
        if owns_client:
            await http.aclose()

    if response.is_error:
        detail = response.text[:200]
        raise AgentkitError(
            "UPSTREAM_ERROR",
            f"Upstream request failed with {response.status_code}"
            + (f": {detail}" if detail else ""),
            status=response.status_code,
        )

    try:
        return response_model.model_validate(response.json())
    except (ValueError, ValidationError) as error:
        raise AgentkitError(
            "UNEXPECTED_RESPONSE", "Upstream response did not match the schema"
        ) from error
