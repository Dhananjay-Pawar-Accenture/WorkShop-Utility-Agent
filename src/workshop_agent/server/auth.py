"""Microsoft Entra ID (Azure AD) token validation for the REST API.

Set AAD_TENANT_ID and AAD_CLIENT_ID (the API app registration) to enable.
If AAD_TENANT_ID is empty, auth is off (local dev only).
"""
import os

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

_bearer = HTTPBearer(auto_error=False)
_jwks: jwt.PyJWKClient | None = None


def _config() -> tuple[str, str]:
    return os.getenv("AAD_TENANT_ID", ""), os.getenv("AAD_CLIENT_ID", "")


def _client(tenant: str) -> jwt.PyJWKClient:
    global _jwks
    if _jwks is None:
        _jwks = jwt.PyJWKClient(f"https://login.microsoftonline.com/{tenant}/discovery/v2.0/keys")
    return _jwks


def current_user(creds: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> dict:
    if os.getenv("TRUST_FORWARDED_JWT") == "true":
        # Kyma: the XSUAA approuter has already authenticated the user and forwards their JWT. A
        # NetworkPolicy lets only that approuter reach this pod, so the token is read, not re-verified.
        if not creds:
            raise HTTPException(401, "Missing bearer token")
        try:
            return jwt.decode(creds.credentials, options={"verify_signature": False})
        except Exception:
            raise HTTPException(401, "Invalid token")
    tenant, client_id = _config()
    if not tenant:
        return {"sub": "dev", "name": "Local dev"}
    if not creds:
        raise HTTPException(401, "Missing bearer token", headers={"WWW-Authenticate": "Bearer"})
    try:
        key = _client(tenant).get_signing_key_from_jwt(creds.credentials).key
        claims = jwt.decode(
            creds.credentials,
            key,
            algorithms=["RS256"],
            audience=[client_id, f"api://{client_id}"],
            issuer=f"https://login.microsoftonline.com/{tenant}/v2.0",
        )
    except Exception:
        raise HTTPException(401, "Invalid token", headers={"WWW-Authenticate": "Bearer"})
    return claims
