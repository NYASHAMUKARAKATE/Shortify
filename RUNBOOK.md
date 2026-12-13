# Shortify Operational Runbook

Troubleshooting guide for common production and local incidents.

## 1. Health Check & Diagnostics

```bash
curl -i http://localhost:8000/health
```

- `200 {"status":"ok","database":"ok","redis":"ok"}`: All dependencies healthy.
- `503 {"status":"degraded",...}`: Inspect whichever dependency reports `"error"`.

Every request returns an `X-Request-ID` header. Filter JSON logs by that ID:

```bash
kubectl logs -l app=shortify-api | grep "<request_id>"
```

## 2. Database Issues (PostgreSQL)

**Symptoms:** `/health` returns `"database": "error"`, API returns `500` on link/user routes.

Checks:
1. Verify container/pod status:
   - Local: `docker compose ps` and `docker compose logs postgres`
   - K8s: `kubectl get pods` and `kubectl describe pod <postgres-pod>`
2. Verify `DATABASE_URL` in `.env` or `shortify-secret` matches credentials and host.
3. Check pending Alembic migrations:
   ```bash
   poetry run alembic current
   poetry run alembic upgrade head
   ```

## 3. Redis Issues (Cache & Rate Limiter)

**Symptoms:** `/health` returns `"redis": "error"`, redirects fall back or fail, rate limiting errors.

Checks:
1. Ping Redis:
   ```bash
   docker compose exec redis redis-cli ping
   ```
2. Inspect cached URL keys:
   ```bash
   docker compose exec redis redis-cli KEYS "shortify:url:*"
   ```
3. Clear stale redirect cache for a specific short code:
   ```bash
   docker compose exec redis redis-cli DEL "shortify:url:<short_code>"
   ```
4. Inspect or reset a client rate-limit counter:
   ```bash
   docker compose exec redis redis-cli GET "shortify:rl:<client_ip>"
   docker compose exec redis redis-cli DEL "shortify:rl:<client_ip>"
   ```

## 4. Celery Worker Issues (Click Analytics)

**Symptoms:** Redirects succeed (`307`), but `total_clicks` / `recent_clicks` stop updating.

Checks:
1. Check worker logs:
   ```bash
   kubectl logs -l app=shortify-worker --tail=100
   ```
2. Check queue backlog in Redis broker DB (`1`):
   ```bash
   docker compose exec redis redis-cli -n 1 LLEN celery
   ```
3. Trigger a smoke task:
   ```bash
   poetry run python -c "from shortify.worker.tasks import ping; print(ping.delay().get(timeout=5))"
   ```
4. Verify `CELERY_BROKER_URL` and `CELERY_RESULT_BACKEND` match the Redis service host.

## 5. Startup Refused in Production

**Symptom:** App exits on startup with `ValidationError: SECRET_KEY must be set to a secure value in production.`

**Fix:** Generate a strong random key and set `SECRET_KEY` in the environment / Kubernetes Secret:

```bash
openssl rand -hex 32
```

## 6. High 429 Rate

**Symptoms:** Clients receive `429 Too Many Requests` with `Retry-After`.

Checks:
1. Confirm traffic is legitimate or abusive via `request_completed` logs.
2. Adjust `RATE_LIMIT_REQUESTS` and `RATE_LIMIT_WINDOW_SECONDS` in `.env` or `k8s/configmap.yaml`, then restart API pods.
