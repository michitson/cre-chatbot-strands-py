"""Request authentication for the chat endpoints.

Clients may send ``Authorization: Bearer <JWT>``; whether it is required and
verified is a deployment choice, selected with the ``AUTH_MODE`` env var:

- ``bypass`` (default) — accept every request, header ignored. For local
  development, where the chat client may still be sending a token out of
  habit.
- ``cognito`` — require a bearer token and verify it as an Amazon Cognito
  user-pool JWT against the pool's published JWKS (signature, expiry,
  audience, issuer). Needs the ``cognito`` extra (``python-jose``) and the
  ``COGNITO_REGION`` / ``COGNITO_USER_POOL_ID`` / ``COGNITO_USER_POOL_CLIENT_ID``
  env vars.

``authenticate`` returns ``None`` when the request may proceed, or an error
string suitable for a 401 body.
"""

from __future__ import annotations

import json
import os
import urllib.request
from functools import lru_cache
from typing import Mapping, Optional


def authenticate(headers: Mapping[str, str]) -> Optional[str]:
    mode = os.getenv("AUTH_MODE", "bypass").strip().lower()
    if mode == "bypass":
        return None
    if mode != "cognito":
        return f"Unknown AUTH_MODE={mode!r}"

    auth_header = headers.get("authorization") or headers.get("Authorization") or ""
    if not auth_header.lower().startswith("bearer "):
        return "Missing bearer token"
    return _verify_cognito_jwt(auth_header[7:].strip())


@lru_cache(maxsize=1)
def _jwks(issuer: str) -> dict:
    with urllib.request.urlopen(f"{issuer}/.well-known/jwks.json") as response:
        return json.loads(response.read())


def _verify_cognito_jwt(token: str) -> Optional[str]:
    try:
        from jose import jwt
        from jose.exceptions import JWTError
    except ImportError:
        return "AUTH_MODE=cognito requires the 'cognito' extra (python-jose)"

    region = os.getenv("COGNITO_REGION", "")
    pool_id = os.getenv("COGNITO_USER_POOL_ID", "")
    client_id = os.getenv("COGNITO_USER_POOL_CLIENT_ID", "")
    if not (region and pool_id and client_id):
        return "Cognito env not configured (COGNITO_REGION/USER_POOL_ID/CLIENT_ID)"

    issuer = f"https://cognito-idp.{region}.amazonaws.com/{pool_id}"
    try:
        kid = jwt.get_unverified_header(token).get("kid")
        key = next((k for k in _jwks(issuer)["keys"] if k["kid"] == kid), None)
        if key is None:
            return "Signing key not found in JWKS"
        jwt.decode(token, key, algorithms=["RS256"], audience=client_id, issuer=issuer)
        return None
    except (JWTError, KeyError, ValueError) as exc:
        return f"Invalid token: {exc}"
    except Exception as exc:  # pragma: no cover - network/JWKS failures
        return f"Token verification failed: {exc}"
