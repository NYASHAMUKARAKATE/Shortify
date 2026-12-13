# Shortify

Enterprise URL Shortener & Analytics Platform built with async FastAPI, PostgreSQL, Redis, and Celery.

## Features

- **Authentication**: User registration, Argon2 password hashing, JWT bearer auth (`POST /api/v1/users/register`, `POST /api/v1/users/login`, `GET /api/v1/users/me`).
- **Link Management**: Base62 short codes, custom aliases, optional `expires_at` timestamps, pagination, and soft delete (`POST/GET/DELETE /api/v1/links`).
- **High-Throughput Redirects**: `GET /{short_code}` with Redis cache-aside reads, cache warming on creation, TTL capping for expiring links, `410 Gone` for expired links, and `Accept`-header HTML/JSON error negotiation.
- **Async Analytics & Privacy**: Click events dispatched to **Celery** (Redis broker) with salted SHA-256 IP hashing (`ip_hash`) and mock GeoIP `country` enrichment. Aggregated stats via `GET /api/v1/links/{id}/stats?group_by=day|week|country|referrer&days=30`.
- **Resilience & Observability**: Sliding-window Redis rate limiting (`429` + `X-RateLimit-*` headers), `structlog` JSON logging with `X-Request-ID` correlation IDs, global sanitized `500` exception handler, and deep `/health` checks (DB + Redis).
- **Production Deployment**: 12-factor `pydantic-settings` config (rejects default `SECRET_KEY` in production), multi-stage non-root `Dockerfile` with Gunicorn + Uvicorn workers, Kubernetes manifests (`k8s/`), GHCR CI/CD workflow, and Locust load tests.

## Architecture

```text
HTTP Client ──▶ FastAPI (Gunicorn / Uvicorn workers)
                  ├── Auth & Link API  (/api/v1/*)
                  ├── Redirect Router  (/{short_code})
                  └── Health Probe     (/health)
                        │          │            │
                        ▼          ▼            ▼
                   PostgreSQL    Redis       Celery Worker
                   (SQLAlchemy)  (Cache &    (Click hashing,
                                  RateLimit)  GeoIP, DB write)
```

## Tech Stack

| Layer | Technology |
| --- | --- |
| API | Python 3.11+, FastAPI, Pydantic v2 |
| Database | PostgreSQL 16, SQLAlchemy 2.0 (async), Alembic |
| Cache & Rate Limit | Redis 7 (`redis-py` async) |
| Background Worker | Celery 5 (Redis broker/backend) |
| Observability | `structlog` (JSON stdout), `X-Request-ID` |
| Testing | Pytest, pytest-asyncio, httpx, fakeredis |
| Deployment | Docker (multi-stage), Gunicorn, Kubernetes, GitHub Actions |

## Quick Start

```bash
# 1. Install dependencies & git hooks
poetry install
poetry run pre-commit install

# 2. Configure environment
cp .env.example .env

# 3. Start PostgreSQL and Redis
docker compose up -d

# 4. Run migrations
poetry run alembic upgrade head

# 5. Start the API
poetry run uvicorn shortify.main:app --reload

# 6. Start the Celery worker (separate terminal)
poetry run celery -A shortify.worker.celery_app worker --loglevel=info
```

Interactive OpenAPI docs are available at `http://localhost:8000/docs` (Swagger UI) and `http://localhost:8000/redoc`.

## API Overview

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| `GET` | `/health` | No | Deep DB & Redis health check (`200` / `503`) |
| `POST` | `/api/v1/users/register` | No | Register a new user |
| `POST` | `/api/v1/users/login` | No | Obtain JWT access token |
| `GET` | `/api/v1/users/me` | Yes | Current authenticated user profile |
| `POST` | `/api/v1/links` | Yes | Create short URL (rate-limited, warms cache) |
| `GET` | `/api/v1/links` | Yes | List active user links (paginated) |
| `DELETE` | `/api/v1/links/{url_id}` | Yes | Soft delete link & invalidate cache |
| `GET` | `/api/v1/links/{url_id}/stats` | Yes | Aggregated click analytics (`group_by`, `days`) |
| `GET` | `/{short_code}` | No | Redirect (`307`), `404` missing, `410` expired (HTML/JSON) |

## Testing & Quality

```bash
poetry run pytest tests/ -v
poetry run black --check src/ tests/
poetry run isort --check-only src/ tests/
poetry run flake8 src/ tests/
poetry run mypy src/
```

For load testing with Locust, see [LOAD_TESTING.md](LOAD_TESTING.md).

## Docker & Kubernetes

Build the production image:

```bash
docker build -t shortify:local .
```

Deploy Kubernetes manifests (update placeholder secrets in `k8s/secret.yaml` first):

```bash
kubectl apply -k k8s/
```

## CI/CD

Pull requests and pushes to `main` / `master` run [.github/workflows/ci.yml](.github/workflows/ci.yml):

1. **Lint** — `black`, `isort`, `flake8`, `mypy`
2. **Test** — `pytest` against PostgreSQL & Redis service containers
3. **Docker** — Buildx image build; pushes to GHCR on merges to `main` / `master`

## Operations

See [RUNBOOK.md](RUNBOOK.md) for troubleshooting database, Redis, Celery, and deployment issues.
