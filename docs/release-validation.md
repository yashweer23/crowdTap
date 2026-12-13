# CrowdPulse 0.14.0-rc.1 · release validation

12 December 2026. The starting archive was `CrowdPulse-Phase13.zip`, SHA-256 `de7c55ee82752ac43a8f738cd1bab5f13483b5a9f1e226d643987ce25c7b5216`. Its 119 files were extracted into a new directory. All database writes, including the deliberate cache edit, used a new private PostgreSQL cluster. No existing database, Compose project or volume was used.

## Release decision

| Path | Status | Evidence |
| --- | --- | --- |
| Offline demonstration over HTTP | Passed | With PostgreSQL stopped and the ordinary API running, the Vite proxy served the demo route shell and labelled frozen report. JSON matched the detail payload. Markdown and all 95 CSV rows downloaded. The first two counts were zero and blank. |
| Native PostgreSQL application with labelled input | Passed | Fresh migration through `0005`, real cache writes, immutable snapshot reopening, one interactive forecast, worker completion, four exports and crash recovery. |
| Live Wikimedia search | Failed | One proxied `GET /api/v1/topics/search?q=Python&limit=5` returned HTTP 504 `provider_timeout` after 6.11 s. The API used a six-second deadline and zero retries. |
| Live article resolution and pageview retrieval | Not exercised | Search yielded no candidates. No further live-provider attempts were made. |
| Docker Compose / nginx | Not exercised | Docker Engine, socket and Compose CLI were unavailable. The native run used PostgreSQL, Uvicorn and Vite. |
| Browser walkthrough and screenshots | Not exercised | No connected browser extension was available. Remote Chrome received `ERR_CONNECTION_REFUSED` at the isolated loopback URL. HTTP route access and downloads were checked separately. Visual demo labelling, chart toggles, event selection, Overview link navigation and browser downloads remain open. |

## Database and analytical evidence

The database exercise used a synthetic upstream transport outside the project, separate from the bundled demo. It returned two MediaWiki candidates (41 and 42). Article 42 was explicitly selected. The pageview adapter received 100 views per observed day before the spike, 220 on day 66 and 150 afterward, with zero on day 0 and day 1 absent. Dates are UTC, starting 2020-01-01. Only the upstream HTTP responses were substituted. The application handled parsing, resolution, PostgreSQL writes, snapshot creation, model fitting and report generation. These fixture IDs and URLs describe this run only.

| Workflow | Status | Evidence |
| --- | --- | --- |
| Clean locked installation | Passed | Fresh Python 3.12.16 environment installed 35 packages from `uv.lock`. The initial 8-second download limit timed out on a wheel. With a 60-second package-download limit and four concurrent downloads, locked installation finished. Fresh `npm ci` installed 46 packages on Node 24.24.0. |
| Migration, worker startup and proxy | Passed | Native PostgreSQL 17.12, new UTF-8 database, `alembic current` = `0005 (head)`. The worker started as its own OS process. Proxied readiness returned HTTP 200, database connected. |
| Search, selection and cache | Passed | Fixture candidates 41 and 42 were exposed through the search endpoint. For selected article 42 the first 75-day request fetched Jan 1–Mar 15 in one call. Repeat made zero calls. Extension to Apr 4 made one call for Mar 16–Apr 4 only. Transport paths and retrieval metadata agreed. SQL returned 95 rows, 95 distinct series/date keys and 94 observed counts. |
| Snapshot immutability | Passed | Preparation used zero upstream calls. Snapshot `fb1b81e0-7448-4115-9d66-7a9115e99c90`, hash `a2c783f6f0982b5216399ad088705097c164cf5dac8a42f39b43845321550e28`. Updating the Jan 1 cache count from 0 to 999 left the entire reopened snapshot equal, including its zero and hash. |
| Forecast to saved report | Passed | Horizon 7, inspected model last-value naive, selected model weekly seasonal naive. Five selection origins were disjoint from the holdout at cutoff 2020-03-28. Worker completed report `14c79263-db18-48f6-8537-c9c8d08866f0`. Saved selection, backtest, holdout and forward results equalled the interactive forecast. The recent-completed query used by Overview returned this ID. |
| Reopening and four downloads | Passed | Snapshot and report deep links served the SPA shell. After restarting the ordinary API without the fixture transport, the saved snapshot, report and JSON export reopened. Markdown preserved the zero, missing day, crossing and withheld fit. Observations CSV had 95 rows. Forecast CSV had 168 rows. For a representative forward, backtest and holdout prediction, target, cutoff, prediction, available bounds, actual and signed error agreed with JSON. |
| Duplicate submit and worker restart | Passed | Two identical POSTs before claim returned the same queued job. With the snapshot table briefly locked in the private database, the first real worker claimed the job and was killed. A fresh process recovered it after lease expiry. The same POST after completion returned the same ID and SQL counted one completed row for that action. |
| Five-topic comparison and decay | Passed | The comparison endpoint loaded five distinct 366-day fixture snapshots (1,830 calendar rows), preserved order, returned tied totals over 365 shared dates, null indices for incomplete baselines and 20% shares on positive dates. The selected March 7 decay event returned a day-1 crossing and a withheld fit. |
| Backend checks | Passed after one fix | Ran `python -m checks.phaseN_check` once for N = 3 through 13. This includes failure/missing-day handling, constant inputs, leakage, interval coverage, lifecycle sensitivity, decay and frozen exports. The Phase 9 incomplete-week explanation failed initially. Only the affected test was rerun after the fix and passed. |
| Frontend | Passed | `npm run typecheck` and `npm run build` each passed once. Vite retained its size advisory for the separate lazy-loaded Plotly chunk. |

### Recovery observations

One action UUID, `1ec997a7-4a34-4f2f-a1d5-5a5fc92e488b`, was used throughout. Elapsed times start at first submission. The validation used a temporary database read barrier to observe each durable claim. Neither the clock nor the lease was shortened.

| Seconds | State | Attempts | Observation |
| ---: | --- | ---: | --- |
| 0.06 | queued | 0 | Duplicate submit returned identical status |
| 2.92 | running | 1 | First claim committed, worker killed before reading snapshot |
| 93.66 | running | 2 | Replacement worker held a new ownership token |
| 93.77 | completed | 2 | One frozen payload, cleared token, lease and error; report reopened |

### Timings and limits

Single observations on Debian GNU/Linux 13 x86-64, native PostgreSQL 17.12 over loopback, one report worker and one BLAS thread. Times include frontend proxy and API response handling. The comparison timing excludes snapshot creation.

| Operation | Input | Elapsed |
| --- | --- | ---: |
| Initial fixture retrieval | 75 days, one upstream fixture response | 43.4 ms |
| Cached repeat | 75 days, zero upstream requests | 12.5 ms |
| Extension | 95 requested days, 20 new days | 24.1 ms |
| Five-topic comparison | 5 × 366 calendar days | 35.0 ms |
| Forecast | 95 days, 7-day horizon, five selection windows plus holdout | 232.2 ms |
| Save to observed completion | Same snapshot, Explorer, decay and forecast; eligible forecast result reused | 2.53 s |

Inspected bounds: retrieval defaults to 366 inclusive days (configured ceiling 1,096), 90-day chunks (ceiling 180), at most 12 chunks and a 25-second total deadline (ceiling 30). The provider defaults to a six-second attempt and one retry (ceilings eight seconds and two retries). Forecasts allow four horizons up to 90 days, four candidates, five selection windows, one holdout and one forward origin, at most 28 candidate calls, 365 training days per fit and 60 optimizer iterations. Each worker claims one job, renews its 90-second lease every 20 seconds and permits three attempts before explicit retry.

### Commands and addresses exercised

From the extracted project's `backend/` and `frontend/`, respectively:

```bash
UV_CONCURRENT_DOWNLOADS=4 UV_HTTP_TIMEOUT=60 UV_HTTP_RETRIES=0 uv sync --locked
npm ci --fetch-retries=0 --fetch-timeout=8000 --no-audit --no-fund
```

The isolated native cluster used the PostgreSQL 17.12 binaries from the validation-only `@embedded-postgres/linux-x64@17.12.0-beta.19` distribution. Its binaries and data are excluded from the release. Startup used `initdb -D rc-data -U crowdpulse --pwfile=init-password --auth-host=scram-sha-256 --auth-local=scram-sha-256 --locale=C -E UTF8`, a loopback listener on port 15432 and a new database created with `CREATE DATABASE crowdpulse`. Unix socket creation was unavailable in the workspace, so the private cluster ran with `unix_socket_directories = ''`.

With `POSTGRES_PORT=15432`, `BACKEND_PORT=18143` and `FRONTEND_PORT=15143` in the private project environment:

```bash
# backend/, with the new PostgreSQL database ready
.venv/bin/alembic upgrade head
.venv/bin/alembic current
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 18143

# backend/, separate terminal
.venv/bin/python -m app.reporting.worker

# frontend/, separate terminal
node node_modules/vite/bin/vite.js --host 127.0.0.1
```

The fixture run used a temporary Uvicorn entry point wrapping this app with `httpx.MockTransport`. The live search, final saved-report reopening and database-stopped demo used the ordinary app. These HTTP URLs worked through Vite:

- `http://127.0.0.1:15143/api/v1/health/ready`
- `http://127.0.0.1:15143/trend-explorer?dataset=fb1b81e0-7448-4115-9d66-7a9115e99c90`
- `http://127.0.0.1:15143/reports/14c79263-db18-48f6-8537-c9c8d08866f0`
- `http://127.0.0.1:15143/reports/demo` and `/api/v1/reports/demo/exports/observations`

### Changes made

Restored the forward explanation when automatic selection defaults to last-value naive and the final week is incomplete. Phase 9's existing drift/gap check already covered this defect. The calculation, selection scores and interval methods were untouched. OpenAPI and UI identify RC1. The archive includes the existing lockfiles, five migrations and frozen synthetic demo.

## Isolated Compose startup

From a fresh extraction, use the following commands in a terminal with Docker Compose v2. Choose a previously unused Compose project name if this one already exists. Set free host ports in the new project's `.env` (example: `POSTGRES_PORT=25432`, `BACKEND_PORT=18143`, `FRONTEND_PORT=15143`). The port inside the database container stays 5432.

```bash
cd crowdpulse
cp .env.example .env
# Set your own POSTGRES_PASSWORD and the three host ports in .env.
docker compose -p crowdpulse-phase14-rc1 up --build -d
docker compose -p crowdpulse-phase14-rc1 exec backend alembic current
docker compose -p crowdpulse-phase14-rc1 ps -a
```

To close the remaining release gates locally, check [proxied readiness](http://localhost:15143/api/v1/health/ready), then open [the demo](http://localhost:15143/reports/demo) and download its observations. Follow the README portfolio walkthrough with live Wikimedia access. Reload the saved snapshot, switch a two-topic comparison between Absolute and Share, select a decay event on an eligible snapshot, then open the completed report from Overview and download an export. Shut down only the named RC stack with `docker compose -p crowdpulse-phase14-rc1 down`.

