"""
Auth middleware.

Provides a FastAPI dependency that extracts and verifies the Supabase JWT
from the Authorization: Bearer <token> header.

Uses PyJWT's PyJWKClient to fetch Supabase's JWKS endpoint and verify tokens
with whatever algorithm Supabase currently uses (ES256 for ECC P-256 keys,
HS256 for legacy shared-secret keys). This means the backend automatically
handles Supabase key rotations without any config changes.

Usage:
    from middleware.auth import get_current_user
    from uuid import UUID

    @router.get("/protected")
    async def route(user_id: UUID = Depends(get_current_user)):
        ...

The dependency returns the authenticated user's UUID (from the JWT 'sub' claim).
Any invalid, expired, or missing token causes a 401 Unauthorized response.
"""

import logging
from uuid import UUID

import jwt
from jwt import PyJWKClient, PyJWKClientError
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from config.settings import get_settings

logger = logging.getLogger(__name__)
security = HTTPBearer()

# ── JWKS client (module-level singleton, lazily initialised) ──────────────────
# PyJWKClient fetches the JWKS from Supabase on first use and caches it for
# `lifespan` seconds so we don't hit the endpoint on every request.
_jwks_client: PyJWKClient | None = None


def _get_jwks_client() -> PyJWKClient:
    """
    Return a cached PyJWKClient pointed at Supabase's JWKS endpoint.

    The JWKS endpoint publishes the public keys used to sign user JWTs.
    Supabase currently uses ECC P-256 (ES256) for new projects.
    The client caches the key set for 1 hour before re-fetching.
    """
    global _jwks_client
    if _jwks_client is None:
        settings = get_settings()
        jwks_url = f"{settings.SUPABASE_URL}/auth/v1/.well-known/jwks.json"
        logger.debug("[auth] Initialising PyJWKClient with JWKS URL: %s", jwks_url)
        _jwks_client = PyJWKClient(
            uri=jwks_url,
            cache_jwk_set=True,
            lifespan=3600,          # re-fetch the key set every hour
        )
    return _jwks_client


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
) -> UUID:
    """
    FastAPI dependency: verify the Supabase JWT and return the user's UUID.

    Supports:
      - ES256 (ECC P-256) — Supabase's current signing algorithm
      - RS256 (RSA)        — future-proofed
      - HS256 (Shared Secret) — legacy fallback for older Supabase projects

    Raises:
        HTTPException 401: If the token is missing, malformed, expired, uses
                           an unsupported algorithm, or has an invalid signature.
    """
    token = credentials.credentials
    settings = get_settings()

    # ── Attempt 1: JWKS-based verification (ES256 / RS256) ───────────────────
    try:
        jwks_client = _get_jwks_client()
        signing_key = jwks_client.get_signing_key_from_jwt(token)

        payload = jwt.decode(
            token,
            signing_key.key,
            algorithms=["ES256", "RS256"],
            audience="authenticated",
            options={"verify_exp": True},
        )

        user_id_str: str | None = payload.get("sub")
        if not user_id_str:
            raise ValueError("JWT payload missing 'sub' claim")

        return UUID(user_id_str)

    except PyJWKClientError as exc:
        # JWKS fetch failed or key not found — try legacy HS256 fallback
        logger.debug("[auth] JWKS verification failed (%s), trying HS256 fallback", exc)
    except jwt.ExpiredSignatureError:
        logger.warning("[auth] JWT expired (ES256 path)")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication token has expired. Please sign in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    except jwt.InvalidTokenError as exc:
        logger.debug("[auth] ES256 token invalid (%s), trying HS256 fallback", exc)
    except Exception as exc:
        logger.debug("[auth] JWKS path error (%s), trying HS256 fallback", exc)

    # ── Attempt 2: Legacy HS256 (shared secret) ───────────────────────────────
    # Used for older Supabase projects still on the shared JWT secret.
    jwt_secret = settings.SUPABASE_JWT_SECRET
    if not jwt_secret:
        logger.warning("[auth] No SUPABASE_JWT_SECRET configured for HS256 fallback")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        payload = jwt.decode(
            token,
            jwt_secret,
            algorithms=["HS256"],
            audience="authenticated",
            options={"verify_exp": True},
        )
        user_id_str = payload.get("sub")
        if not user_id_str:
            raise ValueError("JWT payload missing 'sub' claim")
        return UUID(user_id_str)

    except jwt.ExpiredSignatureError:
        logger.warning("[auth] JWT verification failed: token expired (HS256 path)")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication token has expired. Please sign in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    except (jwt.InvalidTokenError, ValueError, Exception) as exc:
        logger.warning("[auth] JWT verification failed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token.",
            headers={"WWW-Authenticate": "Bearer"},
        )
