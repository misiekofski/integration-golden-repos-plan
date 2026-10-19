# Local JWT issuer

A throwaway OpenID-ish issuer for local development and CI, so that
`AUTH_ENABLED=true` is the default in every environment including a laptop, and the
real token-validation path is the one under test.

Doc 01 §6 calls this out as important and says to build it early. The reason is
scheduling, not security: without it, every participant's first hour of day one is
spent waiting for somebody to grant them tenant access, and the usual workaround —
turning auth off locally — means the auth code is first exercised in Azure.

## Use

```bash
docker compose up -d jwt-issuer        # from repos/golden-rest-python

TOKEN=$(curl -s -X POST localhost:8080/token \
  -d 'scope=Orders.Read Orders.Write' | jq -r .access_token)

curl -H "Authorization: Bearer $TOKEN" localhost:8000/v1/customers
```

Point the service at it:

```
AUTH_ISSUER=http://localhost:8080
AUTH_AUDIENCE=api://orders
AUTH_JWKS_URL=http://localhost:8080/.well-known/jwks.json
```

Switching to Entra ID is three environment variables and no code change — which is
the property the whole arrangement exists to demonstrate.

## What it is not

It issues a token to anyone who asks, with any scopes they ask for. There is no
client authentication, no consent, no user store. **It must never run anywhere but
a laptop or a CI runner.**

The RSA key is generated fresh on every start and never written to disk. That is
deliberate: there is no long-lived private key near the repo for a scanner to find
or for an operator to promote into an environment that matters.

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/.well-known/openid-configuration` | Discovery |
| GET | `/.well-known/jwks.json` | Public key, for `AUTH_JWKS_URL` |
| GET/POST | `/token` | Mint a token. `scope`, `sub`, `audience`, `expires_in` |
| GET | `/health` | Liveness |

## Lab use

Module 1 hands participants a token with only `Orders.Read` and asks them to work
out why a `POST` returns 403 rather than 401 — the distinction between *who are
you* and *you may not*, which is the one people most often get wrong in their own
services.

```bash
curl -s -X POST localhost:8080/token -d 'scope=Orders.Read' | jq -r .access_token
```
