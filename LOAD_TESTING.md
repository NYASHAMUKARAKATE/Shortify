# Load Testing with Locust

## Prerequisites

Install Locust in an isolated environment or dev venv:

```bash
pip install locust
```

Ensure PostgreSQL, Redis, the Shortify API (`http://localhost:8000`), and the Celery worker are running.

## Run a Headless Benchmark

```bash
locust -f locustfile.py \
  --headless \
  -u 50 \
  -r 10 \
  -t 60s \
  --host http://localhost:8000 \
  --html load_test_report.html
```

## Traffic Mix

- **80%** `GET /{short_code}` (redirect hot path, Redis cache hit)
- **10%** `POST /api/v1/links` (link creation + cache warming)
- **10%** `GET /api/v1/links/{id}/stats?group_by=country` (analytics SQL aggregation)

## Key Metrics to Watch

- **p95 / p99 latency** on `GET /{short_code}` (target `< 25ms` on cache hit)
- **429 rate** (adjust `RATE_LIMIT_REQUESTS` when benchmarking raw throughput)
- **Error rate** (`0%` excluding intentional 429s)
- **Celery queue depth** in Redis DB `1` (`LLEN celery`)
