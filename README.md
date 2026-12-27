# SproutVibe

A self-hosted plant care PWA. Track your plants, log journal entries, set watering and fertilizing schedules, and receive push notifications when tasks are due.

**Try it out:** [demo.sproutvibe.net](https://demo.sproutvibe.net/) — no account needed, resets nightly.

**Stack:** FastAPI (Python) + React/Vite frontend, installable as a PWA or Android APK.
**Deploy:** Docker Compose (simple) or Kubernetes via Helm (production).

---

## Table of contents

- [Quick start](#quick-start)
- [Configuration](#configuration)
- [Production deployment](#production-deployment)
  - [Docker Compose](#docker-compose)
  - [Kubernetes / Helm](#kubernetes--helm)
- [Development setup](#development-setup)
- [Android APK](#android-apk)
- [MCP server](#mcp-server)
- [Advanced](#advanced)

---

## Quick start

```bash
cp .env.example .env
bash scripts/generate-secrets.sh   # fills in JWT_SECRET, VAPID keys, prompts for the rest
docker compose up -d
```

Open `http://localhost` in your browser. The admin account is created on first startup using `ADMIN_EMAIL` / `ADMIN_PASSWORD`.

---

## Configuration

All configuration is via environment variables. Use `.env` for Docker Compose or a Kubernetes secret for Helm.

| Variable | Required | Description |
|---|---|---|
| `JWT_SECRET` | **Yes** | Secret used to sign login tokens. Generate with `openssl rand -hex 32` |
| `ADMIN_EMAIL` | No | Email of the admin account created on first startup |
| `ADMIN_PASSWORD` | No | Password for the admin account |
| `ADMIN_NAME` | No | Display name for the admin account (default: `Admin`) |
| `DATABASE_URL` | No | SQLite path (default) or PostgreSQL connection string |
| `VAPID_PRIVATE_KEY` | No | VAPID private key — required for push notifications |
| `VAPID_PUBLIC_KEY` | No | VAPID public key — required for push notifications |
| `VAPID_EMAIL` | No | VAPID contact address, e.g. `mailto:admin@example.com` |
| `AI_PROVIDER` | No | AI care provider: `anthropic` or `openai` |
| `ANTHROPIC_API_KEY` | No | Anthropic API key for AI care suggestions |
| `ANTHROPIC_MODEL` | No | Anthropic model (default: `claude-haiku-4-5-20251001`) |
| `OPENAI_API_KEY` | No | OpenAI API key for AI care suggestions |
| `OPENAI_MODEL` | No | OpenAI model (default: `gpt-5.6-luna`) |
| `PERENUAL_API_KEY` | No | Perenual API key for plant species search |
| `DEV_MODE` | No | Set to `true` to enable `/dev/*` debug endpoints (never in production) |

### Generating secrets

The included script generates `JWT_SECRET` and VAPID keys automatically, and prompts for everything else:

```bash
# Native (needs openssl + python3 + cryptography package):
bash scripts/generate-secrets.sh

# Or with Docker — no local dependencies needed:
docker run --rm -it \
  -v "$(pwd)/tmp:/out" \
  -e OUTPUT=/out/.env \
  -e K8S_OUTPUT=/out/sprout-secrets.yaml \
  python:3.12-slim \
  sh -c "pip install cryptography -q && bash /dev/stdin" < scripts/generate-secrets.sh
```

The Docker variant writes `tmp/.env` (for Docker Compose) and `tmp/sprout-secrets.yaml` (ready to `kubectl apply`).

### Optional: config.yml

As an alternative to environment variables, mount a `config.yml` at `/app/config.yml` in the backend container:

```bash
cp config.example.yml config.yml
# fill in API keys, then mount it:
# - ./config.yml:/app/config.yml:ro
```

---

## Production deployment

### Docker Compose

Suitable for a single server with a reverse proxy (e.g. Caddy or nginx) handling HTTPS.

**1. Generate secrets**

```bash
bash scripts/generate-secrets.sh
# Output is written to stdout — copy the .env block into your .env file,
# or use -e OUTPUT=.env to write it directly.
```

**2. Configure**

```bash
cp .env.example .env
# Edit .env — at minimum set JWT_SECRET, ADMIN_EMAIL, ADMIN_PASSWORD
```

**3. Start**

```bash
docker compose up -d
```

The backend listens on port `8000`, the frontend on port `80`. Put a reverse proxy in front and terminate TLS there.

**Caddy example** (`Caddyfile`):

```
sprout.example.com {
    reverse_proxy localhost:80
}
```

**4. Update**

```bash
docker compose pull
docker compose up -d
```

---

### Kubernetes / Helm

Sprout uses the [bjw-s app-template](https://bjw-s-labs.github.io/helm-charts/) Helm chart. Images are published to GitHub Container Registry:

- `ghcr.io/jorisdejosselin/sprout-backend`
- `ghcr.io/jorisdejosselin/sprout-frontend`

**1. Generate the Kubernetes secret**

```bash
# With Docker (outputs tmp/sprout-secrets.yaml):
docker run --rm -it \
  -v "$(pwd)/tmp:/out" \
  -e K8S_OUTPUT=/out/sprout-secrets.yaml \
  python:3.12-slim \
  sh -c "pip install cryptography -q && bash /dev/stdin" < scripts/generate-secrets.sh

kubectl apply -f tmp/sprout-secrets.yaml
```

The secret must be named `sprout-secrets` in the `sprout` namespace and contain:
`JWT_SECRET`, `ADMIN_EMAIL`, `ADMIN_PASSWORD`, `VAPID_PRIVATE_KEY`,
`VAPID_PUBLIC_KEY`, `AI_PROVIDER`, `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`,
`PERENUAL_API_KEY`.

**2. Customize Helm values**

Edit `deploy/helm-values.yaml` — at minimum set your hostname:

```yaml
route:
  main:
    hostnames:
      - sprout.example.com   # ← your domain
```

If you're using a traditional Ingress controller instead of a Gateway API controller, see the commented-out `ingress` block in `deploy/helm-values.yaml`.

**3. Deploy**

```bash
helm repo add bjw-s https://bjw-s-labs.github.io/helm-charts
helm repo update

helm upgrade --install sprout oci://ghcr.io/bjw-s/helm/app-template \
  --version 4.6.2 \
  --namespace sprout --create-namespace \
  --values deploy/helm-values.yaml
```

**4. Update to a new release**

```bash
helm upgrade sprout bjw-s/app-template \
  --namespace sprout \
  --values deploy/helm-values.yaml \
  --set controllers.backend.containers.main.image.tag=vX.Y.Z \
  --set controllers.frontend.containers.main.image.tag=vX.Y.Z
```

**Using Skaffold (for development against a cluster)**

```bash
cp skaffold.env.example skaffold.env
# edit SKAFFOLD_DEFAULT_REPO and BASE_DOMAIN in skaffold.env
skaffold dev
```

---

## Development setup

See [CONTRIBUTING.md](CONTRIBUTING.md) for the full dev workflow. Quick version:

```bash
cp .env.example .env
docker compose -f docker-compose.dev.yml up
```

- Frontend (Vite HMR): `http://localhost:5173`
- Backend (uvicorn --reload): proxied via Vite at `/api`

---

## Android APK

Download the latest signed APK from the [Releases](../../releases) page.

1. On Android, enable **Install unknown apps** in Settings.
2. Open the downloaded APK to install.
3. On first launch, enter your Sprout server URL (e.g. `https://sprout.example.com`).

---

## MCP server

Sprout ships an MCP server that lets Claude Desktop manage your plants via natural language. See [`mcp/README.md`](mcp/README.md).

---

## Advanced

- [Kiosk / demo mode](docs/kiosk-mode.md) — let visitors explore without signing up

---

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for dev setup, running tests, and code style guidelines.

---

## Controlling who can sign up

By default anyone who can reach your instance can create an account. If you
expose Sprout to the internet, close signups:

```yaml
ALLOW_REGISTRATION: "false"        # no self-service signup at all
```

Or keep it open only to people you invite:

```yaml
REGISTRATION_INVITE_CODE: "some-shared-secret"
```

With a code set, the signup form asks for it and rejects anything else. With
`ALLOW_REGISTRATION=false` the signup form is not shown at all, and the API
refuses registration regardless of the invite code.

Existing accounts and login are unaffected either way, and the default stays
open so upgrading does not lock anyone out of an instance they are still
setting up.

---

## Care advice

The app knows how to water, feed and place about 120 common house plants and 60 for
the balcony or patio, without an API key or internet. Close relatives get the same advice. Perenual and the AI
provider are only asked for plants it doesn't cover.

The list is in [`backend/house_plants/plants.yaml`](backend/house_plants/plants.yaml),
and is easy to add to.

---

## Winter mode

Most house plants rest in winter, and the same watering all year is too much for
them. Pick your winter under **Settings → Plant care**, and in those months:

- there is more time between waterings, depending on the plant: twice as long for
  a snake plant, no difference for a fern
- feeding is paused until spring, without reminders
- plants that grow or bloom in winter, such as cyclamen, are left alone

You can also pick an interval for winter yourself, for each task.

---

## Outdoor plants and weather

A plant can live indoors, outdoors, or outdoors under a roof. Once you set a
town under **Settings → Plant care**, watering of the plants outside follows the
weather there:

- Hot, dry days bring the next watering closer, cool ones put it off. On days we
  know the weather of, this replaces winter mode for watering.
- 10 mm of rain counts as a watering, less rain counts for part of one. Under a
  roof it doesn't count. A due task goes away when it has rained enough.
- When a night gets too cold for some of the plants, you get one message about it
  with your reminders.

The weather comes from [Open-Meteo](https://open-meteo.com/), which needs no key
and is free for [non-commercial use](https://open-meteo.com/en/terms). The server
asks for it every few hours, and only sends the location, rounded to about 10 km.
Looking up a town sends what you typed. Without a location it is never contacted.

---

## License

[MIT](LICENSE) — do whatever you like with it.
