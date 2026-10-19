"""Token validation and scope enforcement.

Doc 01 section 6. JWKS cached with a TTL, ``iss`` / ``aud`` / ``exp`` / ``nbf``
verified, clock skew handled, scope checked per operation.

Local dev points ``jwks_url`` at the containerised self-signed issuer in
``tools/jwt-issuer`` so nobody is blocked waiting for tenant access on day one;
Azure points it at Entra ID. Nothing else changes between the two.

The deliberately-broken variant used in the lab ("find the bug") lives on a lab
branch, not here -- see doc 07. This file is the correct one.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Any

import httpx
import jwt
from jwt import PyJWKClient

from integration_platform.errors import Forbidden, Unauthenticated

DEFAULT_LEEWAY_SECONDS = 60
"""Clock skew tolerance. Azure AD and a container clock will disagree by seconds."""

DEFAULT_JWKS_TTL_SECONDS = 600
"""How long a fetched key set is trusted before refetch. Key rollover is rare."""


@dataclass(frozen=True, slots=True)
class Principal:
    """The authenticated caller.

    ``scopes`` is normalised from both ``scp`` (delegated, space-separated) and
    ``roles`` (application permissions, a list) so call sites need not care which
    flow the token came from.
    """

    subject: str
    scopes: frozenset[str]
    claims: dict[str, Any] = field(default_factory=dict)

    @property
    def client_id(self) -> str | None:
        """Return the calling application's ID, if the token carries one."""
        value = self.claims.get("azp") or self.claims.get("appid") or self.claims.get("client_id")
        return str(value) if value is not None else None

    def has_scope(self, *required: str) -> bool:
        """Return whether the principal holds every scope in ``required``."""
        return set(required).issubset(self.scopes)

    def require(self, *required: str) -> None:
        """Raise :class:`Forbidden` unless the principal holds every required scope.

        The error names the missing scopes: a developer integrating against the API
        should not have to guess, and the scope names are public anyway.
        """
        missing = sorted(set(required) - self.scopes)
        if missing:
            raise Forbidden(f"Token is missing required scope(s): {', '.join(missing)}")


def scopes_from_claims(claims: dict[str, Any]) -> frozenset[str]:
    """Normalise ``scp`` / ``scope`` / ``roles`` claims into one scope set."""
    collected: set[str] = set()
    for key in ("scp", "scope"):
        raw = claims.get(key)
        if isinstance(raw, str):
            collected.update(raw.split())
        elif isinstance(raw, list):
            collected.update(str(item) for item in raw)
    roles = claims.get("roles")
    if isinstance(roles, list):
        collected.update(str(item) for item in roles)
    return frozenset(collected)


class _CachedJWKClient:
    """A :class:`PyJWKClient` that is rebuilt once its TTL expires.

    PyJWKClient caches keys itself but never expires them, so a long-lived Functions
    worker would hold a stale key set across a rollover.
    """

    def __init__(self, jwks_url: str, ttl_seconds: int, timeout_seconds: float) -> None:
        self._jwks_url = jwks_url
        self._ttl = ttl_seconds
        self._timeout = timeout_seconds
        self._lock = threading.Lock()
        self._client: PyJWKClient | None = None
        self._fetched_at = 0.0

    def get(self) -> PyJWKClient:
        """Return a client whose key set is no older than the TTL."""
        now = time.monotonic()
        with self._lock:
            if self._client is None or (now - self._fetched_at) > self._ttl:
                self._client = PyJWKClient(
                    self._jwks_url,
                    cache_keys=True,
                    timeout=int(self._timeout),
                )
                self._fetched_at = now
            return self._client

    def invalidate(self) -> None:
        """Drop the cached key set -- called when a kid misses, for rollover."""
        with self._lock:
            self._client = None


class TokenValidator:
    """Validates bearer tokens against a JWKS endpoint.

    Every check that can be turned off is on: signature, ``iss``, ``aud``, ``exp``,
    ``nbf``. If you find yourself passing ``verify_aud=False`` to make a test go
    green, the test is wrong.
    """

    def __init__(
        self,
        *,
        issuer: str,
        audience: str,
        jwks_url: str,
        algorithms: tuple[str, ...] = ("RS256",),
        leeway_seconds: int = DEFAULT_LEEWAY_SECONDS,
        jwks_ttl_seconds: int = DEFAULT_JWKS_TTL_SECONDS,
        timeout_seconds: float = 5.0,
    ) -> None:
        """Configure the validator. All arguments come from settings, none from a request."""
        self.issuer = issuer
        self.audience = audience
        self.algorithms = list(algorithms)
        self.leeway = leeway_seconds
        self._keys = _CachedJWKClient(jwks_url, jwks_ttl_seconds, timeout_seconds)

    def validate(self, token: str) -> Principal:
        """Verify ``token`` and return the :class:`Principal` it describes.

        Raises :class:`Unauthenticated` for anything wrong with the token itself.
        The message stays vague on purpose -- an attacker probing the endpoint
        learns nothing from "token is invalid" that helps them forge one.
        """
        try:
            signing_key = self._keys.get().get_signing_key_from_jwt(token)
        except jwt.PyJWKClientError as exc:
            self._keys.invalidate()
            raise Unauthenticated("Token signing key could not be resolved") from exc
        except (httpx.HTTPError, OSError) as exc:
            # The IdP being down is our problem, not the caller's, but we cannot
            # authenticate them either -- 401 with a clear log line.
            raise Unauthenticated("Identity provider unreachable") from exc
        except (jwt.PyJWTError, ValueError) as exc:
            # Resolving the key parses the token's header first, so garbage input
            # fails here rather than at decode. Without this clause a malformed
            # Authorization header is an unhandled exception and a 500 -- which
            # hands an unauthenticated caller a cheap way to fill the error budget.
            raise Unauthenticated("Token is invalid") from exc

        try:
            claims: dict[str, Any] = jwt.decode(
                token,
                signing_key.key,
                algorithms=self.algorithms,
                audience=self.audience,
                issuer=self.issuer,
                leeway=self.leeway,
                options={
                    "require": ["exp", "iat", "iss", "aud", "sub"],
                    "verify_signature": True,
                    "verify_exp": True,
                    "verify_nbf": True,
                    "verify_iat": True,
                    "verify_aud": True,
                    "verify_iss": True,
                },
            )
        except jwt.ExpiredSignatureError as exc:
            raise Unauthenticated("Token has expired") from exc
        except jwt.InvalidTokenError as exc:
            raise Unauthenticated("Token is invalid") from exc

        subject = str(claims.get("sub", ""))
        if not subject:
            raise Unauthenticated("Token is invalid")

        return Principal(subject=subject, scopes=scopes_from_claims(claims), claims=claims)


def bearer_token(authorization_header: str | None) -> str:
    """Pull the token out of an ``Authorization`` header, or raise.

    Case-insensitive on the scheme, because RFC 7235 says it is and real clients
    send ``bearer``.
    """
    if not authorization_header:
        raise Unauthenticated("Authorization header is missing")
    scheme, _, token = authorization_header.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise Unauthenticated("Authorization header must be a Bearer token")
    return token.strip()
