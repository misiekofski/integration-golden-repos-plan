"""A self-signed JWT issuer for local development and CI.

Doc 01 section 6: "Local dev uses a containerised self-signed JWT issuer so nobody
is blocked by tenant access on day one. This also makes auth testable in CI.
This is important -- build it early."

It speaks the subset of OpenID Connect the services need and nothing else:

  GET  /.well-known/openid-configuration   discovery
  GET  /.well-known/jwks.json              the public key
  POST /token                              client credentials, any client
  GET  /token?scope=...                    the same, for a browser or curl

The key is RSA, generated fresh on every start. That is the single most important
property of this thing: there is no long-lived private key anywhere near the repo,
so there is nothing a scanner can find and nothing an operator can accidentally
promote to an environment that matters.

THIS IS NOT AN IDENTITY PROVIDER. It issues a token to anyone who asks, with any
scopes they request. It exists so that `AUTH_ENABLED=true` is the default
everywhere -- including locally -- and so the real validation path is the one under
test. Point AUTH_ISSUER at Entra ID and nothing in the services changes.
"""

from __future__ import annotations

import base64
import json
import os
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlparse

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

ISSUER = os.environ.get("ISSUER", "http://localhost:8080")
AUDIENCE = os.environ.get("AUDIENCE", "api://orders")
PORT = int(os.environ.get("PORT", "8080"))
DEFAULT_SCOPES = os.environ.get("DEFAULT_SCOPES", "Orders.Read Orders.Write")
TOKEN_TTL_SECONDS = int(os.environ.get("TOKEN_TTL_SECONDS", "3600"))
KID = "local-dev-key-1"

_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
_pem = _key.private_bytes(
    encoding=serialization.Encoding.PEM,
    format=serialization.PrivateFormat.PKCS8,
    encryption_algorithm=serialization.NoEncryption(),
)


def _b64(value: int, length: int) -> str:
    return base64.urlsafe_b64encode(value.to_bytes(length, "big")).decode().rstrip("=")


def jwks() -> dict[str, Any]:
    numbers = _key.public_key().public_numbers()
    return {
        "keys": [
            {
                "kty": "RSA",
                "use": "sig",
                "alg": "RS256",
                "kid": KID,
                "n": _b64(numbers.n, 256),
                "e": _b64(numbers.e, 3),
            }
        ]
    }


def discovery() -> dict[str, Any]:
    return {
        "issuer": ISSUER,
        "jwks_uri": f"{ISSUER}/.well-known/jwks.json",
        "token_endpoint": f"{ISSUER}/token",
        "authorization_endpoint": f"{ISSUER}/authorize",
        "grant_types_supported": ["client_credentials"],
        "id_token_signing_alg_values_supported": ["RS256"],
        "scopes_supported": DEFAULT_SCOPES.split(),
    }


def mint(scopes: str, subject: str, audience: str, ttl: int) -> str:
    now = int(time.time())
    claims = {
        "iss": ISSUER,
        "aud": audience,
        "sub": subject,
        "iat": now,
        "nbf": now,
        "exp": now + ttl,
        "jti": str(uuid.uuid4()),
        "scp": scopes,
        "azp": "local-dev-client",
    }
    return jwt.encode(claims, _pem, algorithm="RS256", headers={"kid": KID})


class Handler(BaseHTTPRequestHandler):
    server_version = "local-jwt-issuer/1.0"

    def _send(self, status: int, payload: dict[str, Any]) -> None:
        body = json.dumps(payload, indent=2).encode("utf-8")
        self.send_response(status)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(body)))
        self.send_header("cache-control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _params(self) -> dict[str, str]:
        parsed = urlparse(self.path)
        params = {k: v[0] for k, v in parse_qs(parsed.query).items()}
        length = int(self.headers.get("content-length") or 0)
        if length:
            raw = self.rfile.read(length).decode("utf-8")
            content_type = self.headers.get("content-type", "")
            if "json" in content_type:
                params.update(json.loads(raw))
            else:
                params.update({k: v[0] for k, v in parse_qs(raw).items()})
        return params

    def _handle(self) -> None:
        path = urlparse(self.path).path
        if path in ("/.well-known/jwks.json", "/jwks"):
            self._send(200, jwks())
        elif path == "/.well-known/openid-configuration":
            self._send(200, discovery())
        elif path in ("/token", "/oauth2/v2.0/token"):
            params = self._params()
            scopes = params.get("scope", DEFAULT_SCOPES)
            token = mint(
                scopes=scopes,
                subject=params.get("sub", params.get("client_id", "local-dev-user")),
                audience=params.get("audience", AUDIENCE),
                ttl=int(params.get("expires_in", TOKEN_TTL_SECONDS)),
            )
            self._send(
                200,
                {
                    "access_token": token,
                    "token_type": "Bearer",
                    "expires_in": TOKEN_TTL_SECONDS,
                    "scope": scopes,
                },
            )
        elif path == "/health":
            self._send(200, {"status": "ok"})
        else:
            self._send(404, {"error": "not_found", "path": path})

    def do_GET(self) -> None:
        self._handle()

    def do_POST(self) -> None:
        self._handle()

    def log_message(self, fmt: str, *args: Any) -> None:
        print(f"[jwt-issuer] {fmt % args}", flush=True)


def main() -> None:
    print(f"[jwt-issuer] issuer={ISSUER} audience={AUDIENCE} scopes={DEFAULT_SCOPES!r}", flush=True)
    print(f"[jwt-issuer] listening on 0.0.0.0:{PORT}", flush=True)
    print("[jwt-issuer] THIS IS NOT AN IDENTITY PROVIDER. Local development only.", flush=True)
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()  # noqa: S104


if __name__ == "__main__":
    main()
