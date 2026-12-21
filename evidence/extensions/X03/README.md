# X03 evidence ? Independent Read-Only REST API

| File | What it is |
|---|---|
| `api_tests.log` | Actual pytest output for `tests/integration/test_extension_api.py` (9 passed) |
| `endpoints_smoke.json` | Live HTTP smoke run against `http://127.0.0.1:8000` over all 13 documented GET endpoints plus `/docs` and `/openapi.json` |
| `api_service.stdout.log` / `api_service.stderr.log` | Captured uvicorn service logs from the recorded live smoke run |
| `api_service.pid` | Launcher PID recorded while the service was running for the smoke run (stopped afterwards) |

## Recorded results

* Service `sctp-rest-api` version `1.0.0`, API version `v1`, base URL
  `http://127.0.0.1:8000`, read-only local process.
* All 15 checked paths (13 documented GET endpoints + `/docs` + `/openapi.json`) returned
  HTTP 200 against real verified data; `endpoints_smoke.json` records `all_ok: true`,
  response sizes, elapsed milliseconds, pagination totals and counts.
* Read-only guard: `POST /api/v1/products`, `PUT /health`, `DELETE /api/v1/catalog` and
  `PATCH /health` returned HTTP 405 with structured error code `method_not_allowed`.
* CORS allows `http://127.0.0.1:8501` and `http://localhost:8501` only; a foreign origin
  receives no `access-control-allow-origin` header.
* Integration tests: **9 passed** (health/docs/OpenAPI, catalogue, products, samples,
  hourly filters/pagination, streaming windows, quality, benchmarks, graph, discovery
  search, structured errors, CORS).
* Warm `/api/v1/products/{name}/sample` includes first-time SHA-256 and contract
  validation of the product read-back copy (observed ~6.8 s cold for `traffic_hourly_v1`;
  later calls are cached). Discovery search uses the local persistent Qdrant index
  (658 points) and returns real source passages only.
* The API was stopped after the smoke run and before capturing the API-offline dashboard
  screenshot; local persistent Qdrant allows one owner process.

## How to start

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\104_start_api.ps1
```

Stop the API before rebuilding the Qdrant index; local persistent Qdrant allows
one owner process.
