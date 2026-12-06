"""Clerk OAuth access-token verification, mirroring @clerk/backend's logic.

Clerk issues two kinds of OAuth access tokens:
- JWT (header ``typ: at+jwt``) -> verified locally against the instance JWKS.
- Opaque (``oat_...``)           -> verified with the Clerk Backend API.

Implements the MCP SDK ``TokenVerifier`` protocol, so it can also be passed to
``MCPServer(token_verifier=...)`` if you drop the per-path API key pattern.
"""

import base64
import logging
import re
from typing import Any

import anyio.to_thread
import httpx
import jwt
from mcp.server.auth.provider import AccessToken

logger = logging.getLogger(__name__)

_JWT_FORMAT = re.compile(r"^[A-Za-z0-9\-_]+\.[A-Za-z0-9\-_]+\.[A-Za-z0-9\-_]+$")
_OAUTH_JWT_TYPES = {"at+jwt", "application/at+jwt"}
_OAUTH_OPAQUE_PREFIX = "oat_"


def frontend_api_url(publishable_key: str) -> str:
    """Derive the Clerk Frontend API (authorization server) URL from a publishable key."""
    encoded = re.sub(r"^pk_(test|live)_", "", publishable_key)
    decoded = base64.b64decode(encoded + "=" * (-len(encoded) % 4)).decode()
    return "https://" + decoded.replace("$", "", 1)


def protected_resource_metadata(*, issuer: str, resource_url: str) -> dict[str, Any]:
    """RFC 9728 metadata, same shape as @clerk/mcp-tools' generator."""
    return {
        "resource": resource_url,
        "authorization_servers": [issuer],
        "token_types_supported": ["urn:ietf:params:oauth:token-type:access_token"],
        "token_introspection_endpoint": f"{issuer}/oauth/token",
        "token_introspection_endpoint_auth_methods_supported": [
            "client_secret_post",
            "client_secret_basic",
        ],
        "jwks_uri": f"{issuer}/.well-known/jwks.json",
        "authorization_data_types_supported": ["oauth_scope"],
        "authorization_data_locations_supported": ["header", "body"],
        "key_challenges_supported": [
            {
                "challenge_type": "urn:ietf:params:oauth:pkce:code_challenge",
                "challenge_algs": ["S256"],
            }
        ],
        "service_documentation": "https://clerk.com/docs",
    }


class ClerkTokenVerifier:
    def __init__(
        self,
        *,
        publishable_key: str,
        secret_key: str,
        api_url: str = "https://api.clerk.com",
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self.issuer = frontend_api_url(publishable_key)
        self._secret_key = secret_key
        self._api_url = api_url.rstrip("/")
        self._http = http_client or httpx.AsyncClient(timeout=10.0)
        self._jwks = jwt.PyJWKClient(f"{self.issuer}/.well-known/jwks.json", cache_keys=True)

    async def verify_token(self, token: str) -> AccessToken | None:
        try:
            if _JWT_FORMAT.match(token):
                return await self._verify_jwt(token)
            if token.startswith(_OAUTH_OPAQUE_PREFIX):
                return await self._verify_opaque(token)
        except Exception:
            logger.info("Clerk token verification failed", exc_info=True)
        return None

    async def _verify_jwt(self, token: str) -> AccessToken | None:
        if jwt.get_unverified_header(token).get("typ") not in _OAUTH_JWT_TYPES:
            return None

        signing_key = await anyio.to_thread.run_sync(self._jwks.get_signing_key_from_jwt, token)
        claims: dict[str, Any] = jwt.decode(
            token,
            signing_key.key,
            algorithms=["RS256"],
            issuer=self.issuer,
            leeway=5,
            options={"verify_aud": False, "require": ["exp", "sub"]},
        )
        scopes = claims.get("scp") or str(claims.get("scope") or "").split()
        return AccessToken(
            token=token,
            client_id=str(claims.get("client_id", "")),
            scopes=list(scopes),
            expires_at=claims.get("exp"),
            subject=claims.get("sub"),
            claims=claims,
        )

    async def _verify_opaque(self, token: str) -> AccessToken | None:
        response = await self._http.post(
            f"{self._api_url}/v1/oauth_applications/access_tokens/verify",
            json={"access_token": token},
            headers={"authorization": f"Bearer {self._secret_key}"},
        )
        if response.status_code != 200:
            return None

        data: dict[str, Any] = response.json()
        if data.get("revoked") or data.get("expired"):
            return None

        expiration = data.get("expiration")  # milliseconds
        return AccessToken(
            token=token,
            client_id=str(data.get("client_id", "")),
            scopes=list(data.get("scopes") or []),
            expires_at=int(expiration) // 1000 if expiration else None,
            subject=data.get("subject"),
        )
