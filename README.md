# Garmin Personal MCP

A personal, read-only MCP server for Garmin Connect data used in training, nutrition and recovery analysis. It is not affiliated with Garmin. Data returned to an MCP client may also be sent to that client's model provider; use only providers you trust with health data.

This checkout is a personal fork. The legacy plugin and registry metadata point to upstream published artifacts, which do not contain these changes; do not use them to install this fork.

**HTTP requests are authenticated with a secret URL. HTTPS is mandatory for remote access.** Anyone who obtains the URL has full access to the exposed Garmin data. Protect the URL as a password and follow the logging instructions below before exposing the service.

## Data and privacy

The server reads supported Garmin Personal API endpoints for daily activity, sleep, HRV, heart rate, stress, body battery, weight, nutrition, training and fitness. Garmin's [Personal API Swagger](https://developer.garmin.com/gc-developer-program/personal/swagger-docs) documents the available endpoints. Availability of a metric depends on the device, account, recording and Garmin API; this has not been tested with a real account. The server applies an explicit allowlist to returned fields; unknown fields, GPS coordinates and routes are omitted. This conservative policy may omit useful Garmin fields until reviewed. The activity-download tool is not provided. Tool annotations are hints, not an access-control mechanism.

## Local use

Use Python 3.12 or later and install with `uv sync --locked`. Run `uv run --locked garmin-personal-mcp auth` to save a personal API key securely on the local host, then run `uv run --locked garmin-personal-mcp` for stdio. The Garmin configuration directory and its key and bearer-token files must be owned by the user and inaccessible to group/other users. The key is exchanged for a bearer token, which is cached locally. Both are secrets.

The Garmin API address is fixed to `https://personal.connectapi.garmin.com`; redirects and environment-configured proxies are disabled. `GARMIN_PERSONAL_API_BASE_URL`, if set, must equal the official address. Never enable verbose HTTP logging or put secrets in command arguments, version control, images or logs.

## HTTP access and Docker / Dokploy

Generate a unique URL-safe token from at least 256 bits of randomness on a trusted machine:

```sh
python3 -c 'import secrets; print(secrets.token_urlsafe(32))'
```

Keep the output secret; do not run the command in a session whose terminal output or history is shared or recorded. Set it as `MCP_ACCESS_TOKEN` in the Dokploy application's protected environment configuration. A 43-character minimum and URL-safe alphabet are checked at startup, but length cannot prove randomness. Do not use a memorable password or the illustrative test token. If the variable is missing or invalid the HTTP server fails to start. Local stdio remains available without it.

Configure the MCP client with `https://YOUR-DOMAIN/mcp/<MCP_ACCESS_TOKEN>`. Use a valid TLS certificate, and configure the reverse proxy to forward the complete path unchanged. Pass `--allowed-host YOUR-DOMAIN` to the server command so that its Host/Origin checks accept the public hostname. The SDK's unauthenticated `/mcp` path returns 404; the token is checked before every HTTP method, including requests with session IDs. TLS must cover all untrusted network hops; restrict the proxy-to-container connection to a trusted private network. The Compose file publishes no host port. Only the trusted proxy should be attached to a network that can reach the container. `Host` and `Origin` checks are additional protections, not authentication.

To rotate the token, generate a new one and update `MCP_ACCESS_TOKEN` in Dokploy, then recreate the container so its process receives the new environment. Update the client's URL. The old token stops working when the old container is removed; ensure no old instances remain. No image rebuild is needed. A leaked URL must be rotated immediately. The token can be visible to Docker/Dokploy administrators and any process with sufficient access to the container environment.

Provide a separate Garmin API key file outside the repository and point `GARMIN_API_KEY_FILE` at it for Compose. Ensure that the file is a regular file owned by UID 1000 with mode 0600 and readable by the container; check the UID mapping on the host. Docker Compose file-backed secrets are bind mounts, not an encrypted secret store; host and Docker administrators can read them. In Dokploy use its protected secret facility only after verifying that it can mount a readable file without exposing the secret through environment inspection or logs. The token cache is a private tmpfs and disappears on restart. A read-only filesystem, dropped capabilities, no-new-privileges and resource limits are configured in `compose.yaml`. The pinned image digests are for linux/amd64.

### Traefik and other logs

The server disables Uvicorn access logging and replaces the secret path with `/mcp` before passing requests to the MCP SDK. This cannot control logs outside the application. **Before routing traffic, disable Traefik access logs for every router that can reach this service**, including fallback routers and error routes. For a Traefik version that supports per-router observability, apply this to the actual router created by Dokploy (replace `YOUR-ROUTER` with its exact name):

```yaml
labels:
  - "traefik.http.routers.YOUR-ROUTER.observability.accesslogs=false"
```

See [Traefik per-router observability](https://doc.traefik.io/traefik/reference/routing-configuration/http/routing/observability/). Dokploy may generate its own router or use a Traefik version without this option: verify the effective configuration and disable access logging globally if necessary. Do not put the token into router rules, labels or proxy configuration. Also disable or redact URL paths in tracing, error monitoring, CDN/WAF and any upstream proxies. MCP clients, browser history and client-side HTTP logs may record the full URL; configure them accordingly. Test with a disposable token and inspect all relevant logs before using real data. Treat any recorded URL as compromised and rotate the token.

## Verification

Run `uv run --locked pytest` and `uv run --locked ruff check .`. Refresh the lock deliberately, audit the resulting full dependency graph and rebuild/test the image after updates. See `SECURITY.md` for vulnerability reporting.
