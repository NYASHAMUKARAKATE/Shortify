# Shortify

Enterprise URL Shortener & Analytics Platform.

## Setup

```bash
poetry install
poetry run pre-commit install
```

## Local Infrastructure

Start PostgreSQL and Redis:

```bash
cp .env.example .env   # adjust values if needed
docker compose up -d
```

Verify services are healthy:

```bash
docker compose ps
```

Tear down:

```bash
docker compose down          # keep data volumes
docker compose down -v       # remove data volumes too
```

## Running Tests

```bash
poetry run pytest tests/ -v
```

## CI

Pull requests and pushes to `main` trigger the [CI workflow](.github/workflows/ci.yml), which runs:

1. **Lint** — black, isort, flake8, mypy
2. **Test** — pytest against real PostgreSQL & Redis service containers
