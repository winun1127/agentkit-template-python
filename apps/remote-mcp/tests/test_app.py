import base64

from mcp.server.auth.provider import AccessToken
from starlette.testclient import TestClient

from agentkit_remote_mcp.app import create_app
from agentkit_remote_mcp.clerk import frontend_api_url

ISSUER = "https://example.clerk.accounts.dev"
MCP_HEADERS = {
    "accept": "application/json, text/event-stream",
    "content-type": "application/json",
    "mcp-protocol-version": "2025-06-18",
}


class StubVerifier:
    async def verify_token(self, token: str) -> AccessToken | None:
        if token == "good":
            return AccessToken(token=token, client_id="client", scopes=[])
        return None


def client() -> TestClient:
    return TestClient(create_app(verifier=StubVerifier(), issuer=ISSUER))


def test_frontend_api_url_from_publishable_key() -> None:
    key = "pk_test_" + base64.b64encode(b"example.clerk.accounts.dev$").decode()
    assert frontend_api_url(key) == ISSUER


def test_health() -> None:
    with client() as c:
        assert c.get("/health").json() == {"ok": True}


def test_protected_resource_metadata() -> None:
    with client() as c:
        body = c.get("/.well-known/oauth-protected-resource/abc/mcp").json()

    assert body["resource"] == "http://testserver/abc/mcp"
    assert body["authorization_servers"] == [ISSUER]


def test_missing_or_invalid_token_returns_401_with_metadata_link() -> None:
    with client() as c:
        for headers in ({}, {"authorization": "Bearer bad"}):
            response = c.post("/abc/mcp", headers=headers, json={})
            assert response.status_code == 401
            assert response.headers["www-authenticate"] == (
                'Bearer resource_metadata="http://testserver/.well-known/oauth-protected-resource/abc/mcp"'
            )


def test_get_returns_405() -> None:
    with client() as c:
        assert c.get("/abc/mcp").status_code == 405


def test_authenticated_request_reaches_mcp() -> None:
    with client() as c:
        response = c.post(
            "/abc/mcp",
            headers={**MCP_HEADERS, "authorization": "Bearer good"},
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
        )

    assert response.status_code == 200, response.text
    tools = response.json()["result"]["tools"]
    assert [tool["name"] for tool in tools] == ["echo"]
    assert "api_key" not in str(tools[0]["inputSchema"])


def test_forwarded_host_is_used_in_generated_urls() -> None:
    with client() as c:
        response = c.post("/abc/mcp", headers={"x-forwarded-host": "mcp.example.com"}, json={})

    assert "http://mcp.example.com/.well-known/" in response.headers["www-authenticate"]
