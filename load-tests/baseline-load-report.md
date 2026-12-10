# PayPilot Baseline / Load Test Report

- **Executed At:** 2026-12-11 00:04:13
- **Target URL:** `http://127.0.0.1:8001`
- **Virtual Users:** 100
- **Duration:** 61.25s

## Overall Metrics

- **Total Requests:** 2857
- **Successful (2xx):** 2857
- **Failed:** 0 (0.0%)
- **Requests per Second (RPS):** **46.64 req/sec**
- **Response Time — Min:** 64.63 ms
- **Response Time — Average:** 2011.02 ms
- **Response Time — P95:** 5709.98 ms
- **Response Time — Max:** 12324.31 ms

## Per-Endpoint Breakdown

| Endpoint | Requests | Success | Failed | Min (ms) | Avg (ms) | P95 (ms) | Max (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|
| `GET /api/categories` | 362 | 362 | 0 | 124.15 | 1981.26 | 5833.46 | 10307.99 |
| `GET /api/profile/finance` | 358 | 358 | 0 | 181.62 | 2015.32 | 5510.29 | 12324.31 |
| `GET /dashboard` | 351 | 351 | 0 | 64.63 | 2001.76 | 5429.54 | 9530.85 |
| `GET /health` | 363 | 363 | 0 | 158.91 | 2032.97 | 5756.46 | 12176.84 |
| `GET /prediction` | 353 | 353 | 0 | 182.18 | 2042.09 | 5948.04 | 12206.08 |
| `GET /savings-tips` | 359 | 359 | 0 | 134.33 | 2064.67 | 6034.13 | 11811.95 |
| `GET /statements/summary` | 361 | 361 | 0 | 153.11 | 1895.96 | 5353.13 | 8937.29 |
| `GET /transactions` | 350 | 350 | 0 | 126.68 | 2056.25 | 5846.7 | 10109.96 |