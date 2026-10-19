"""Token validation.

Every assertion here is a check that can be switched off with one keyword argument,
which is why each one has a test: the failure mode is not "the code is wrong", it is
"someone relaxed it to make a test pass and nobody noticed".

Tokens are signed with a throwaway RSA key generated per session and served from a
JWKS stub, which is exactly what ``tools/jwt-issuer`` does in Docker for local dev.
"""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from integration_platform.errors import Forbidden, Unauthenticated
from integration_platform.security import (
    Principal,
    TokenValidator,
    bearer_token,
    scopes_from_claims,
)

ISSUER = "https://issuer.example/v2.0"
AUDIENCE = "api://orders"
KID = "test-key-1"


@pytest.fixture(scope="session")
def signing_key() -> rsa.RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture(scope="session")
def jwks(signing_key: rsa.RSAPrivateKey) -> dict[str, Any]:
    public = signing_key.public_key()
    numbers = public.public_numbers()

    def b64(value: int, length: int) -> str:
        import base64

        return base64.urlsafe_b64encode(value.to_bytes(length, "big")).decode().rstrip("=")

    return {
        "keys": [
            {
                "kty": "RSA",
                "kid": KID,
                "use": "sig",
                "alg": "RS256",
                "n": b64(numbers.n, 256),
                "e": b64(numbers.e, 3),
            }
        ]
    }


@pytest.fixture(scope="session")
def jwks_url(jwks) -> Iterator[str]:
    """Serve the JWKS over real HTTP on localhost.

    Not a stubbed fetch: PyJWKClient refuses a ``file://`` URI, correctly, and
    stubbing it out would stop these tests from covering the fetch-and-cache path
    at all. A thread and a socket cost a millisecond and keep the test honest.
    """
    body = json.dumps(jwks).encode("utf-8")

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self.send_response(200)
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_args: Any) -> None:
            """Silence the default stderr access log."""

    server = HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/keys"
    finally:
        server.shutdown()
        server.server_close()


@pytest.fixture
def validator(jwks_url: str) -> TokenValidator:
    """A validator pointed at the local JWKS server."""
    return TokenValidator(issuer=ISSUER, audience=AUDIENCE, jwks_url=jwks_url, leeway_seconds=0)


def make_token(signing_key: rsa.RSAPrivateKey, **overrides: Any) -> str:
    now = int(time.time())
    claims: dict[str, Any] = {
        "iss": ISSUER,
        "aud": AUDIENCE,
        "sub": "user-1",
        "iat": now,
        "nbf": now,
        "exp": now + 300,
        "scp": "Orders.Read Orders.Write",
        "azp": "client-1",
    }
    claims.update(overrides)
    pem = signing_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    return jwt.encode(claims, pem, algorithm="RS256", headers={"kid": KID})


class TestValidation:
    def test_accepts_a_well_formed_token(self, validator, signing_key):
        principal = validator.validate(make_token(signing_key))
        assert principal.subject == "user-1"
        assert principal.client_id == "client-1"
        assert principal.has_scope("Orders.Read", "Orders.Write")

    def test_rejects_an_expired_token(self, validator, signing_key):
        now = int(time.time())
        with pytest.raises(Unauthenticated, match="expired"):
            validator.validate(make_token(signing_key, exp=now - 10, iat=now - 100))

    def test_rejects_a_not_yet_valid_token(self, validator, signing_key):
        with pytest.raises(Unauthenticated):
            validator.validate(make_token(signing_key, nbf=int(time.time()) + 600))

    def test_rejects_the_wrong_audience(self, validator, signing_key):
        """A token minted for another API must not open this one."""
        with pytest.raises(Unauthenticated):
            validator.validate(make_token(signing_key, aud="api://someone-else"))

    def test_rejects_the_wrong_issuer(self, validator, signing_key):
        with pytest.raises(Unauthenticated):
            validator.validate(make_token(signing_key, iss="https://evil.example"))

    def test_rejects_a_token_signed_by_another_key(self, validator):
        other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        with pytest.raises(Unauthenticated):
            validator.validate(make_token(other))

    def test_rejects_an_unsigned_token(self, validator):
        """alg=none is the oldest JWT attack and is still worth a regression test."""
        token = jwt.encode({"iss": ISSUER, "aud": AUDIENCE, "sub": "x"}, key="", algorithm="none")
        with pytest.raises(Unauthenticated):
            validator.validate(token)

    def test_rejects_a_token_missing_required_claims(self, validator, signing_key):
        with pytest.raises(Unauthenticated):
            validator.validate(make_token(signing_key, sub=""))

    @pytest.mark.parametrize("garbage", ["", "not.a.token", "a.b", "...."])
    def test_rejects_garbage(self, validator, garbage):
        with pytest.raises(Unauthenticated):
            validator.validate(garbage)

    def test_error_messages_do_not_explain_how_to_forge_one(self, validator, signing_key):
        """Vague on purpose: a probing attacker should learn nothing useful."""
        with pytest.raises(Unauthenticated) as caught:
            validator.validate(make_token(signing_key, aud="api://someone-else"))
        assert "api://" not in str(caught.value)


class TestScopes:
    @pytest.mark.parametrize(
        ("claims", "expected"),
        [
            ({"scp": "a b"}, {"a", "b"}),
            ({"scope": "a b"}, {"a", "b"}),
            ({"scp": ["a", "b"]}, {"a", "b"}),
            ({"roles": ["Reader"]}, {"Reader"}),
            ({"scp": "a", "roles": ["b"]}, {"a", "b"}),
            ({}, set()),
        ],
    )
    def test_normalises_delegated_and_application_claims(self, claims, expected):
        """Call sites must not care which OAuth flow produced the token."""
        assert scopes_from_claims(claims) == expected

    def test_require_names_the_missing_scopes(self):
        principal = Principal(subject="s", scopes=frozenset({"Orders.Read"}))
        with pytest.raises(Forbidden, match=r"Orders.Write"):
            principal.require("Orders.Read", "Orders.Write")

    def test_require_passes_when_all_present(self):
        Principal(subject="s", scopes=frozenset({"a", "b"})).require("a", "b")


class TestBearerHeader:
    def test_extracts_the_token(self):
        assert bearer_token("Bearer abc.def.ghi") == "abc.def.ghi"

    def test_scheme_is_case_insensitive(self):
        """RFC 7235 says so, and real clients send `bearer`."""
        assert bearer_token("bearer abc") == "abc"

    @pytest.mark.parametrize("header", [None, "", "abc", "Basic abc", "Bearer", "Bearer   "])
    def test_rejects_anything_else(self, header):
        with pytest.raises(Unauthenticated):
            bearer_token(header)
