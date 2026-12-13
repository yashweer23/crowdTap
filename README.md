# crowdTap
Public interest and trend intelligence platform using Wikipedia pageviews, time-series forecasting, anomaly detection, attention decay modelling, event intelligence and historical pattern matching.

**Understand attention. Discover trends. Forecast momentum.**

crowdTap explores public attention through English Wikipedia pageviews. Select articles, retrieve daily counts, save immutable datasets, compare topics, inspect unusual dates and forecast daily views.

## Phase 18 · Historical trajectory similarity

Open a saved Explorer dataset and choose **Find similar patterns**. Select a UTC end date and 14 days (default) or 28 days. **Find matches** searches only local snapshots. Select an episode to inspect normalized trajectories with real dates and raw views in the tooltips. Follow-up appears below the matched period. **Explore** opens that specific reference snapshot.

### Upgrade from Phase 17

Keep the existing Compose project name, database volume and `.env`. From the project root run `docker compose up --build -d`. The migration service adds `0008` for frozen similarity results. For native development run `uv run --locked --extra advanced alembic upgrade head` from `backend/` and restart the [API, worker and frontend](#native-development). No new packages or credentials are required.

### Add earlier reference history

With just one 28-day discovery run, a 14-day query ending on its cutoff leaves only the first 14 days for matching and no follow-up. A 28-day query leaves no earlier dates. Prepare more history separately by choosing the day **before the query starts**. For example, a query starting 2026-11-01 uses one of these commands.

```bash
# Compose, from the project root
docker compose run --rm report-worker python -m app.references --end 2026-10-31

# Native, from backend/
uv run --locked --extra advanced python -m app.references --end 2026-10-31
```

This explicit command contacts Wikimedia, reuses the monitored-title resolver, cache and snapshot service, and leaves discovery publications alone. It requests up to 180 inclusive days per catalogue entry, subject to the configured span and earliest supported date. The existing 180-second, 72-request and 24-entry bounds apply. Review skipped or failed entries in the command output. Start a **new search** to use added history.

### Method and provenance

- `trajectory-v1` requires complete daily counts with zeros retained. Scale each matching window independently using `z = (views − mean) / population SD`. Reject SD below the larger of 1 view and 1% of the mean to avoid amplifying noise.
- Euclidean distance is `sqrt(sum((z_query − z_reference)²) / N)` over matching elapsed days. Constrained DTW minimizes summed squared differences along an endpoint-to-endpoint monotone path with a ±2-day band. It takes the same square root after dividing by the original N days. Equal-cost predecessors prefer diagonal, then up, then left. The DTW chart follows this alignment, so a day can repeat. Both methods score all eligible candidates. Lower is closer.
- Locally captured titles and verified selections identify monitored pages by project and page ID. Only English Wikipedia daily user views across all access methods qualify. Exclude the query identity, including aliases. Search the 180 UTC dates strictly before the query. Take at most six overlapping snapshots per article, preferring the longest calendar overlap, then latest capture and descending UUID. With 12 monitored articles the upper bound is 12,024 window slices (24,048 at the catalogue limit of 24) before deduplication.
- Among those snapshots the newest complete capture wins per article and start date, with descending UUID resolving a tie. Rank by distance, project, page ID and start date. Keep at most five episodes, suppressing more than 50% overlap within each article. Freeze this order **before** attaching up to seven days from the same source snapshot. Stop strictly before the query, preserve missing values and mark dates outside the snapshot. This is retrospective evidence. Capture times can be later than the historical dates.
- `POST /api/v1/datasets/{id}/similarity` accepts `{"end":"2026-11-14","length":14,"method":"euclidean"}` or method `dtw`. Omitting the end uses the snapshot end. The result URL `/similarity?result=UUID` uses `GET /api/v1/similarity/{id}`. **Save report** can include that result by its server-issued `similarity_id`. Reopening and exporting use the frozen evidence. Markdown and JSON include dates, hashes, ordered matches and follow-up.

**Synthetic example.** A 14-day query with a single peak of 28 views on day 6 and zero elsewhere exactly matched a series with 61 on day 6 and 5 elsewhere (twice the count plus five). Both distances were zero. Shifting the original peak one day later gave Euclidean distance 1.4676 and DTW distance 0. These numbers illustrate shape matching only.

## Phase 17 · Trend discovery

[Discover](http://localhost:5173/discover) shows two independent rankings for monitored English Wikipedia articles. Category filtering runs locally. Each **Explore** link opens the row’s immutable 28-day dataset. Opening or reloading Discover only reads saved results from `GET /api/v1/discovery`.

### Update from Phase 16

Preserve the existing Compose project name, volume and `.env`. From the project root run `docker compose up --build -d`. The migration service applies additive revision `0007` and the existing report worker also schedules discovery. To run a single refresh manually use `docker compose run --rm report-worker python -m app.discovery`.

For a native installation with PostgreSQL configured, run these from the project root. No new packages or credentials are required. After upgrading, restart the [API and frontend](#native-development) in their own terminals.

```bash
cd backend
uv run --locked --extra advanced alembic upgrade head
uv run --locked --extra advanced python -m app.discovery
uv run --locked --extra advanced python -m app.reporting.worker
```

The middle command is a one-shot refresh for setup or troubleshooting. It can run independently of the long-running worker. Use `WIKIPEDIA_USER_AGENT` with your contact information for live retrieval. The configured pageview request span must allow at least 28 days.

### Catalogue and scoring

Edit [catalogue.json](backend/app/catalogue.json) and bump its version when changing titles or categories. Restart the native API and worker or rebuild Compose. Version `en-wiki-v1` contains 12 entries, three per category. The catalogue accepts up to 24 entries. The first resolved article for each project and page ID wins, including redirected aliases. Failed resolutions remain visible in the coverage denominator.

| Category | Intended article titles |
| --- | --- |
| Technology | Python (programming language), Artificial intelligence, iPhone |
| Film | Inception, Interstellar (film), The Dark Knight |
| Sports | Lionel Messi, Virat Kohli, Serena Williams |
| Business | Microsoft, Apple Inc., Nvidia |

[Policy weekday-momentum-v1](backend/app/analytics/discovery.py) uses 28 inclusive UTC days through two days before the current UTC date. Each publication freezes dates, policy, categories, snapshot IDs, measurements and exclusions.

- **Largest spikes.** For each of the final seven dates take the median at lags 7, 14 and 21 days. Require all four observations, expected views ≥100 and observed minus expected ≥200. Retain the highest percentage uplift per article, then the largest excess, then the earliest date. Rank by uplift, excess and stable article identity. This discovery rule is independent of the 42-day retrospective anomaly detector.
- **Sustained momentum.** Use four consecutive complete seven-day medians. Require a starting median ≥100 daily views, net gain ≥100, at least two positive weekly changes and a positive last change. Rank by 100 × gain / first median, then gain and article identity. Acceleration equals the latest change minus the preceding change, in views per day.
- **Coverage.** Observed zeros count. A gap invalidates the affected weekday and excludes momentum. At least one complete four-date weekday comparison is needed to evaluate an article. Stale cache fallbacks are excluded. A valid publication can have empty boards. When nothing is usable the previous publication stays intact with a stale notice, or Discover reports that no usable data was available.

The worker checks the daily key at startup and every five minutes. PostgreSQL claims each catalogue version, method version and cutoff atomically. Refreshes use the existing sequential providers and title-specific cache with 250 ms spacing, up to 72 HTTP attempts including retries, and a 180-second overall retrieval budget. Each key allows three attempts including manual retries after failure. An interrupted attempt can be reclaimed after 210 seconds. A worker must still own its token to publish. Published keys cannot be replaced. No forecasting or news lookup is involved.

## Phase 16 · Event Intelligence

**Upgrade from Phase 15.** Keep the existing project name, volume and `.env`. From the project root run `docker compose up --build -d`. The migration service applies additive revision `0006` for snapshot-linked news investigations. With a native setup run `uv run --locked --extra advanced alembic upgrade head` in `backend/`, then restart the [API, worker and frontend](#native-development). No dependencies or credentials changed.

1. Choose **Investigate news** on a positive spike in Anomaly Detection. Alternatively open [Event Intelligence](http://localhost:5173/event-intelligence), pick one of the 20 latest saved datasets or enter its ID, then choose a spike. The URL keeps `dataset` and `event_start`.
2. Review the source, observed count and UTC window. The peak is the Phase 7 representative day with the largest upward deviation. The window includes three days either side, ending by yesterday UTC. Edit the 2–80 character phrase and explicitly choose **Search news**. A phrase edit clears the old results. Reopening the event alone never triggers GDELT.
3. Under **Save report**, check **Include this news investigation**. The report request supplies only an `investigation_id` for this section. The API verifies the snapshot and hash and copies the stored result into the queued job. Completed reports, Markdown and JSON retain this evidence without another query. CSV layouts are unchanged.

**API.** `GET /api/v1/datasets` lists recent snapshots. `GET /api/v1/datasets/{id}/news-events` reads grouped spikes. `POST /api/v1/datasets/{id}/investigations` takes `event_start` and `query`. The server derives the article and dates, then sends one quoted phrase to [GDELT DOC 2.0 ArticleList](https://blog.gdeltproject.org/gdelt-doc-2-0-api-debuts/) with UTC start/end filters and a 50-record limit. A five-second HTTP timeout and eight-second overall deadline bound the search. Only transient gateway errors without Retry-After get one retry. Rate limits, timeouts and unusable replies surface separately.

**Interpretation.** [GDELT distinguishes article lists from timelines](https://blog.gdeltproject.org/doc-2-0-updates-1-5-year-searching-and-updated-mobile-interface/). Windows starting before 2017 are unsupported. As a conservative local rule, empty replies for windows beginning more than 84 days ago or replies containing only out-of-window records leave coverage unverified. A completed search without retained matches cannot establish absence of coverage. The adapter reads JSON `articles` with `title`, `url` and `seendate`. It labels this timestamp as seen by GDELT, with no publication-time inference. Domains come from validated HTTP(S) links. No publisher pages are fetched.

Ranking `headline-proximity-v1` favours source names with matching parenthetical qualifiers, phrase matches and proximity to the peak. Timestamp, normalized headline and URL break ties. Bare ambiguous names are labelled. Repeated URLs and matching normalized headlines collapse to their highest-ranked occurrence. Coincidence does not show causation.

## Phase 15 · Advanced forecasting

The four existing models remain the default. On a saved snapshot, open **View forecasting** and check **Include Prophet and XGBoost**. The [advanced model notes](#advanced-models-phase-15) cover evaluation and measured fixture results. Phase 15 requires no migration beyond `0005`.

For a Compose upgrade, keep the existing project name, volume and `.env`, then run `docker compose up --build -d` from the project directory. The backend image installs the advanced extra and libgomp1 for both API and worker. For a native upgrade, use the [native commands](#native-development) and restart both processes. The [Phase 14 record](docs/release-validation.md) remains historical.

### Previous release candidate

**0.14.0-rc.1.** Native PostgreSQL 17.12 passed the migration, cache, snapshot, forecasting, report and worker-recovery checks using labelled upstream fixtures. The bundled demo and downloads also worked with PostgreSQL stopped. Live Wikipedia search timed out, and Compose startup and browser rendering remain open checks. See the [release-validation record](docs/release-validation.md) for commands, timings and the release decision.

### Portfolio walkthrough

1. Open **Reports → Open synthetic demonstration**. The 95-day calendar starts with an observed zero and a missing date. The spike crossed halfway on day 1. Its higher plateau explains why the fitted half-life was withheld. Open **Sources and observations**, then download the observations CSV to inspect those first two dates.
2. With Wikimedia reachable, search for **Python** in Trend Explorer and explicitly choose **Python (programming language)**. Try 2020-01-01 through 2020-03-15, load again, then extend to 2020-04-04. Prepare a dataset and copy its URL.
3. Open **View forecasting**, select seven days and inspect a model. Choose **Save report**, review the settings and open the completed report from Overview. The report keeps the automatic selection, inspected model, evaluation windows and point predictions together. The forecast CSV identifies selection-backtest, holdout and forward rows.

Methodology: [calendar and snapshot identity](#data-quality-and-reproducible-datasets-phase-4), [comparison](#multi-topic-comparison-phase-6), [forecast selection and intervals](#forecasting-and-rolling-origin-evaluation-phases-910), [lifecycle](#trend-lifecycle-phase-11), [attention decay](#attention-half-life-and-decay-phase-12) and [report freezing](#saved-analyses-reports-and-exports-phase-13).

## Structure

```text
crowdTap/
  backend/
    app/
      main.py
      api/          # HTTP routes
      core/         # Settings, logging setup and safe error responses
      db/           # Topics, pageview cache, snapshots and saved reports
      schemas/      # API response models
      providers/    # Wikipedia Action API and Wikimedia Analytics adapters
      services/     # Topics, cache retrieval and snapshot persistence
      analytics/    # Pure dataset preparation and descriptive analytics; no I/O
      reporting/    # PostgreSQL report worker, evidence and export renderers
    alembic/        # Additive migration chain, 0001 through 0008
    pyproject.toml
    uv.lock
    Dockerfile
  frontend/
    src/{components,layouts,pages,services,types}/
    package.json
    package-lock.json
    Dockerfile
    nginx.conf
  compose.yaml
  .env.example
```

Future analytical code must remain independent of FastAPI and database access; providers and services will handle I/O. Reserved Python packages contain no speculative implementations.

## Start with Docker Compose

Requires Docker Engine/Desktop with the Compose v2 plugin. For a new installation, from the extracted project directory:

```bash
cp .env.example .env
# Edit .env and replace POSTGRES_PASSWORD with your own local password.
docker compose up --build -d
```

Compose waits for PostgreSQL, runs the one-shot `migrate` service, then starts the API, report worker and frontend. Migration `0004` introduced dataset snapshots. Additive migration `0005` adds the report queue and frozen reports in one table. Migration `0006` adds news investigations. Migration `0007` adds the discovery runs table. Migration `0008` adds frozen similarity results. Backend workers never run migrations.

To validate alongside an existing installation, use the separate project name and ports in the [RC startup commands](docs/release-validation.md#isolated-compose-startup).

Default local URLs:

| Service | URL |
| --- | --- |
| Frontend | http://localhost:5173 |
| API documentation | http://localhost:8000/docs |
| OpenAPI schema | http://localhost:8000/openapi.json |
| Liveness | http://localhost:8000/api/v1/health/live |
| Readiness | http://localhost:8000/api/v1/health/ready |
| Same-origin readiness through frontend | http://localhost:5173/api/v1/health/ready |

PostgreSQL is available at `localhost:5432`. All published ports bind to the loopback interface. Browser API requests use relative `/api` paths; nginx proxies them to the backend inside Compose. Direct frontend route URLs are supported by nginx's SPA fallback.

```bash
docker compose logs backend migrate report-worker
docker compose run --rm migrate     # Explicitly apply pending migrations
docker compose down                # Stop services; retain database volume
```

Database credentials initialise the persistent volume on its first start. Editing the password in `.env` later does not change an existing database user's password.

## Native development

Requires Python 3.12, uv, Node.js 22.12+ (Node 24 recommended), npm and PostgreSQL. Lockfiles are retained; use `uv sync --locked --extra advanced` and `npm ci` for all six candidates. The advanced extra locks Prophet 1.6.0 and XGBoost 3.4.1 (CPU wheel on Linux x86-64). Native XGBoost needs an OpenMP runtime such as libgomp1 on Debian or libomp on macOS. Omit `--extra advanced` consistently for a smaller four-model install.

Create `.env` as above. Use an existing PostgreSQL instance, or start only the Compose database:

```bash
docker compose up -d postgres
```

Backend terminal, from the project directory:

```bash
cd backend
uv sync --locked --extra advanced
uv run --locked --extra advanced alembic upgrade head
uv run --locked --extra advanced uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Start the report worker in a separate terminal from the project directory. Use the same extra for both processes, including when they share a virtual environment.

```bash
cd backend
uv run --locked --extra advanced python -m app.reporting.worker
```

Frontend terminal, from the project directory:

```bash
cd frontend
npm ci
npm run dev
```

Vite reads the root `.env` for host ports and proxies `/api` to the local backend. If `BACKEND_PORT` changes, use that same value in Uvicorn's `--port` argument. The root `.env` is also loaded by the backend and Alembic; process environment variables take precedence. Only frontend host-port configuration is used by Vite; database credentials are never embedded in the browser bundle.

## Environment variables

| Variable | Example/default | Purpose |
| --- | --- | --- |
| `POSTGRES_USER` | `crowdpulse` | PostgreSQL user |
| `POSTGRES_PASSWORD` | Required | Local database password; replace the example value |
| `POSTGRES_DB` | `crowdpulse` | Database name |
| `POSTGRES_HOST` | `localhost` | Native backend database host; Compose uses `postgres` internally |
| `POSTGRES_PORT` | `5432` | Published database port/native connection port; Compose uses 5432 internally |
| `BACKEND_PORT` | `8000` | Published API port and Vite proxy target |
| `FRONTEND_PORT` | `5173` | Published frontend port and Vite development port |
| `LOG_LEVEL` | `INFO` | DEBUG, INFO, WARNING, ERROR or CRITICAL |
| `READINESS_TIMEOUT_SECONDS` | `3` | Readiness deadline; allowed range 1–30 seconds |
| `CORS_ORIGINS` | `[]` | JSON list of allowed origins, e.g. `["http://localhost:5173"]`; unnecessary with same-origin proxying |
| `WIKIPEDIA_USER_AGENT` | `crowdTap/0.2 (English Wikipedia topic research; local development)` | Descriptive User-Agent; set your real contact URL/email before shared use |
| `WIKIPEDIA_TIMEOUT_SECONDS` | `6` | Per-attempt request deadline, 1–8 seconds |
| `WIKIPEDIA_MAX_RETRIES` | `1` | Additional attempts on transient errors, 0–2 |
| `PAGEVIEWS_MAX_SPAN_DAYS` | `366` | Maximum inclusive request span; 1–1096 |
| `PAGEVIEWS_CHUNK_DAYS` | `90` | Maximum adjacent dates per upstream chunk; 1–180 |
| `PAGEVIEWS_BUDGET_SECONDS` | `25` | Total endpoint wall-clock budget; 5–30 seconds |
| `PAGEVIEWS_RECENT_DAYS` | `7` | Rolling UTC recent-date window; 1–30 days |
| `PAGEVIEWS_FRESHNESS_SECONDS` | `3600` | Recheck observations in that recent window after this interval; 60–86400 seconds |
| `PAGEVIEWS_MISSING_RETRY_SECONDS` | `21600` | Retry successfully queried but unavailable days after this interval; 60–86400 seconds |
| `APP_NAME` | `crowdTap` | Optional native backend OpenAPI title override |

Never commit `.env`. SQLAlchemy constructs connection URLs safely from separate fields, including passwords containing special characters.

## API behaviour and migrations

- `GET /api/v1/health/live`: HTTP 200 with `{"status":"ok"}`; no database request.
- `GET /api/v1/health/ready`: runs `SELECT 1` under a bounded async deadline. HTTP 200 with `{"status":"ready","database":"connected"}`, or HTTP 503 with a sanitized error. Readiness checks connectivity, not migration state or external data availability.
- API errors use `{"error":{"code":"...","message":"..."}}`. Responses do not echo exception details, credentials or validation inputs.
- SQLAlchemy sessions are request scoped. Future write operations must explicitly commit; closing a session rolls back uncommitted work.

Native migration commands, from `backend/`:

```bash
uv run alembic upgrade head
uv run alembic revision -m "describe change"
```

Review each migration before applying it. Existing installations can upgrade without recreating PostgreSQL:

```bash
docker compose build backend migrate frontend report-worker
docker compose run --rm migrate
docker compose up -d
```

## Topic search and selection

Open **Trend Explorer**, enter a topic such as `Python`, and submit with Search or Enter. Review titles, plain-text excerpts and source links, then explicitly select the intended article. Disambiguation pages are labelled and cannot be saved as analysable topics. Search alone writes nothing to the database.

- `GET /api/v1/topics/search?q=Python&limit=10`: trimmed query of 1–200 characters; limit 1–20. Search results are followed by one batched metadata request, not one request per candidate.
- `POST /api/v1/topics/resolve`: JSON `{"page_id":23862,"original_query":"Python"}`. The ID is illustrative; use a page ID returned by search. The server verifies metadata and resolves redirects against Wikipedia before saving; client titles, descriptions and URLs are not accepted.
- `GET /api/v1/topics/{topic_id}`: reload a saved internal UUID, returning the established `http_404` envelope when absent.

The selected UUID is preserved as `/trend-explorer?topic=…`. Refresh reloads the saved topic; Change topic starts another search. Back/forward navigation and superseding requests cancel or ignore stale responses. Invalid links and unavailable services show recoverable errors.

Topics are unique by `en.wikipedia` + Wikipedia page ID. An atomic PostgreSQL upsert reuses the internal ID and refreshes canonical metadata on each resolution. Original query, selected page ID/title, canonical title at resolution and redirect status are preserved separately for each successful selection. Reload returns the most recent selection context; this is a shared local workspace, without user-specific history or authentication.

The upstream host is fixed to `en.wikipedia.org`. Calls use the official Action API, timeouts and bounded retries with a 30-second overall provider deadline. Longer server-requested retry delays are returned as a retryable error instead of retrying early. Empty matches, unavailable providers, deleted articles, disambiguation and database failures have distinct responses. Snippets are converted to plain text and never rendered as HTML. Missing excerpts remain `null`.

Official request documentation: [Search](https://www.mediawiki.org/wiki/API:Search), [Query and redirects](https://www.mediawiki.org/wiki/API:Query), [Pageprops](https://www.mediawiki.org/wiki/API:Pageprops), [TextExtracts](https://www.mediawiki.org/wiki/Extension:TextExtracts#API).

## Historical pageviews (Phase 3)

After selecting an article in **Trend Explorer**, choose start/end dates and click **Load pageviews**. The default period is the last 30 completed UTC calendar days. The selected topic and submitted dates are retained in `/trend-explorer?topic=…&start=YYYY-MM-DD&end=YYYY-MM-DD`; reopening that URL reloads the saved topic and requests the same range through the cache. Changing topics cancels/ignores older responses.

```text
GET /api/v1/topics/{topic_id}/pageviews?start=2020-01-01&end=2020-01-07
```

Both endpoints of the date range are **inclusive**. Dates must be valid `YYYY-MM-DD`, start ≤ end, no earlier than **2015-07-01**, and no later than **yesterday UTC**. Yesterday is a boundary, not a publication guarantee. The maximum span defaults to 366 days; it is configured on the server.

The provider calls the fixed [Wikimedia Analytics per-article endpoint](https://doc.wikimedia.org/generated-data-platform/aqs/analytics-api/reference/page-views.html) using `en.wikipedia`, `all-access`, `user`, and `daily`. Canonical titles are safely encoded as path segments; returned projects (with or without `.org`), title DB keys (spaces/underscores), traffic dimensions, dates and nonnegative integer counts are validated before any observation in a chunk is written. Duplicate/out-of-range dates or mismatched series reject the whole chunk. It reuses the descriptive User-Agent, per-attempt timeout and retry settings from Phase 2, with SOCKS proxy support retained.

The response contains the topic ID/page ID, exact source title/link and filters, requested and available ranges, sorted observations, counts, missing ranges, structured warnings and retrieval timestamps. `coverage` is `complete`, `partial` or `empty`; `freshness` is separately `fresh`, `stale` or `unavailable`. `status` is `partial` if data exists but retrieval failed, was deferred, or includes stale fallbacks—even when date coverage is complete. Observation `origin` and response `origin` distinguish cache, upstream, both or none. `retrieval.upstream_requests` counts actual HTTP attempts, including retries. The interface displays at most ten observations and labels the total count.

Cache policy:

- A series is keyed by topic + project + **exact source title** + traffic dimensions. A primary key on series/date prevents duplicate days. Atomic upserts preserve the newest attempt metadata when concurrent requests finish out of order.
- Each day stores an optional count/retrieval timestamp and latest fetch outcome. No row means never requested; `observed`, `missing`, and `failed` distinguish the other states. Missing counts use SQL `NULL`; API observations omit missing dates and report them in ranges.
- Older observed days are reused. Dates within the last seven UTC days are rechecked after one hour by default. Successful empty responses or recognized Analytics not-found responses are unavailable data, retried after six hours. No absent day or error becomes zero; an explicit upstream zero is retained.
- Failed days remain eligible for retry. If an unavailable/failed refresh has an older real observation, it remains available **as stale fallback**; it is never presented as a fresh successful observation.
- Only required dates are coalesced into sequential chunks (90 days by default), with a maximum of 12 chunks per request. Fresh complete cache hits make no pageview API calls. Overlaps retrieve only missing or refresh-due ranges.
- The default **total endpoint deadline is 25 seconds**, including cache I/O. Up to five seconds are reserved to finalize saved chunks and the response. Retry-After seconds or HTTP dates are honored only when they fit the remaining fetch budget; otherwise the error is returned without retrying early. No background refresh runs.
- Each validated chunk is committed in a short transaction; network requests run outside database transactions. Partial success survives later provider failures. With usable observations, failures return a partial result; without observations, a provider error is returned. A database failure or hard endpoint timeout may return an error, but already committed chunks remain available on retry.

Upgrade an existing installation using the migration commands above (`docker compose run --rm migrate`, or `uv run alembic upgrade head` from `backend/`). The new tables are additive; no existing topic or database is cleared.

## Data quality and reproducible datasets (Phase 4)

In Trend Explorer, select a topic and dates, then choose **Prepare dataset**. This performs one cache-aware retrieval capture, validates it, and atomically saves a self-contained snapshot. It does not fetch the provider a second time to save the result. The request accepts dates only, never browser-supplied counts:

```text
POST /api/v1/topics/{topic_id}/datasets
{"start":"2020-01-01","end":"2020-01-07"}

GET /api/v1/datasets/{dataset_id}
```

The POST returns HTTP 201 with the snapshot ID, capture time, content hash, policy version and payload (source metadata, requested range, prepared observations, quality, readiness, warnings and provenance). Existing date/span limits and the total retrieval deadline also apply. Valid partial/empty captures can be saved; invalid preparation returns `invalid_dataset`, and complete retrieval failures retain the provider error. No snapshot is saved for rejected input.

The saved view uses only stored metadata and values. Its URL includes `dataset=…`; reopening it reads the snapshot without contacting Wikimedia, loading the live topic or merging cache values. A standalone `?dataset=…` link derives its displayed topic/dates from the snapshot. If a link also specifies conflicting topic/dates, the interface rejects the mismatch and offers to restore the snapshot's recorded parameters. Changing topic/dates or choosing **Return to live data** leaves the saved view; the snapshot itself remains unchanged.

Preparation policy **`daily-calendar-v1`** is implemented in `backend/app/analytics/preparation.py` using only the Python standard library. It rejects invalid dates, mismatched source dimensions, out-of-range observations, duplicate dates, negative counts, booleans, fractions, numeric strings and nonfinite numbers. Observations inherit the captured source identity; any supplied row-level dimensions must agree. It sorts valid observations and materializes every requested UTC day. An observed zero stays zero; an absent day becomes `{"views":null,"missing":true}`. There is no interpolation, filling, smoothing or silent repair.

Quality definitions:

| Field | Meaning |
| --- | --- |
| Expected count | All calendar days in the inclusive requested range |
| Observed/missing counts | Returned observations and absent days; observed zero counts as present |
| Coverage percentage | `100 × observed / expected`, rounded to two decimals |
| Complete / partial / empty | Every day observed / some observed / none observed; invalid input is an error, not an empty dataset |
| First/last observed dates | Earliest/latest observation, including zeros; null when empty |
| Longest observed segment | Longest consecutive run without gaps; earliest run wins ties; null when empty |
| All-zero / constant | Computed over observed values only; both null when empty. A single observed value is constant |
| Freshness | Copied at capture and independent of coverage; a complete calendar can still be stale |

Readiness reports availability of observation preview and a complete daily series, all contiguous observed ranges, and machine-readable limitation reasons. All-zero and constant values are valid, with separate no-variation notices. No forecasting/model eligibility is inferred. Publication-delay, failed-provider, stale-fallback and title/redirect warnings are retained. Neither article creation dates nor historical title changes are inferred from the counts.

The SHA-256 content hash uses canonical UTF-8 JSON with sorted object keys, compact separators and nonfinite values forbidden. Inputs are policy version; project, Wikipedia page ID, exact title, access, agent and granularity; inclusive requested dates; and ordered dates, counts and missing indicators. Generated snapshot/internal topic IDs, capture/retrieval timestamps, descriptions, URLs, freshness, quality summaries and other provenance are excluded. Thus identical content under the same policy has the same hash even when captured again with a new snapshot ID. Provenance remains stored in the payload. The hash identifies content; it is not a security signature.

Snapshots store actual JSONB payloads, not mutable cache references. There is no snapshot update API; a PostgreSQL trigger rejects UPDATE statements. Cache changes, renamed topics and later preparation versions do not rewrite old payloads. GET returns stored results without recalculation. Snapshot topic identity is copied rather than linked through cascading deletion. This is not event sourcing or cache-history versioning. A cancelled or timed-out POST can have committed before the client lost its response; repeating it creates another snapshot, potentially with the same hash.

Apply migration `0004` through the existing upgrade commands:

```bash
# Project directory, Docker Compose installation
docker compose build backend migrate frontend report-worker
docker compose run --rm migrate
docker compose up -d

# Or from backend/, with native PostgreSQL configured
uv run alembic upgrade head
```

Phase 4 added no configuration or dependencies; lockfiles are retained.

## Descriptive Trend Explorer (Phase 5)

Follow **Search → select article → choose dates → Prepare dataset → explore**. Preparing or reopening a snapshot automatically loads its descriptive overview and interactive Plotly chart. The chart shows daily pageviews and seven-/30-day trailing averages, with legend toggles, date/value tooltips, zoom and reset. Missing days and moving-average warm-up periods remain gaps. Source metadata, coverage, freshness, warnings and the bounded observation preview stay visible; snapshot identifiers are in a compact details section.

```text
GET /api/v1/datasets/{dataset_id}/explorer
```

This endpoint reads only the stored snapshot and computes analytics using method **`descriptive-v1`**. It returns the snapshot ID/hash, saved source and quality metadata, metrics, daily series, growth windows and structured availability reasons/warnings. It does not contact Wikimedia, refresh the cache, modify snapshots or load current topic metadata. Unsupported preparation policies or malformed prepared calendars return a clear HTTP 422 error. The supported preparation policy is `daily-calendar-v1`.

| Measurement | Definition |
| --- | --- |
| Observed pageviews | Sum of observed counts; excludes missing dates, includes observed zero |
| Average / median daily views | Arithmetic mean / median over observed days only; the denominator for the mean is observed-day count |
| Peak observed views | Maximum observed count; earliest date wins ties, with tied-day count returned |
| Daily variability | Population standard deviation across observed daily counts, measured in pageviews; zero for one observation or a constant series |
| Seven-/30-day trailing average | Arithmetic mean of the current day and preceding 6/29 calendar days; null unless the entire window is inside the snapshot and every day is observed |
| Seven-/30-day growth | Current W days ending on the requested end date versus the immediately preceding W days; both windows must be complete |

Growth returns exact window dates, totals, absolute change and `100 × (current − previous) / previous`. A zero previous total makes percentage growth unavailable while retaining absolute change. Short history or missing days makes the comparison unavailable; it is never shifted backwards or extrapolated. Backend calculations are not rounded; the interface rounds for display.

Empty snapshots have null summary metrics, including total, and a useful empty state. Partial snapshots retain available observed-only metrics with coverage warnings. Complete coverage can still be stale. All-zero and constant series are valid; no trend classification or forecasting eligibility is inferred. Every metric and chart uses the same immutable snapshot; changing topic/dates clears the saved view. Analytics retry reads the snapshot again without refetching observations. The dataset URL restores its analytics on reload.

Phase 5 adds the lazily loaded `plotly.js-basic-dist-min` line-chart bundle and its development types. No backend dependencies, configuration, tables or migrations were added; `0004` remains the migration head. For an existing Compose installation, rebuild with `docker compose up --build -d`. For native development, run `npm ci` from `frontend/` to install the updated locked dependencies; existing startup commands are unchanged.

## Multi-topic comparison (Phase 6)

Open **Compare**, search and select 2–5 distinct English Wikipedia articles, choose an inclusive UTC date range and click **Compare topics**. Aliases resolving to the same project and page ID count as one article. Each topic gets its own immutable snapshot. A failed preparation stays in the selection with a retry action. Editing a comparison can reuse its snapshots for the same articles and dates.

The saved link uses `/compare?datasets=ID1,ID2` in selection order. Reopening sends `POST /api/v1/comparisons` with `{"snapshot_ids":["ID1","ID2"]}` (replace IDs with actual snapshot UUIDs). The endpoint reads stored snapshots and returns all modes together, including source identities, hashes, captured warnings and coverage. Chart and correlation toggles use the returned data locally. Method version is `comparison-v1`. Startup and migration commands remain as above, with migration head `0004`.

| View | Interpretation |
| --- | --- |
| Absolute | Each line preserves observed zeros and its own gaps. Totals and ranks use only dates observed for every article. Compared days gives the common count out of all requested days. With no shared dates, totals and ranks are unavailable. |
| Indexed | The first seven calendar days define each article’s fixed baseline. A value of 150 means 50% above its baseline mean. An incomplete or zero baseline makes that article’s index unavailable. |
| Share of selected articles’ pageviews | Each article’s daily share is its count divided by the combined count, times 100. A missing article observation or zero combined total makes every share unavailable for that day. |
| Growth | The final 7 or 30 calendar days versus the preceding equally long period, using Phase 5 growth rules. Percentage ranks cover eligible articles only. Equal values share rank. Absolute change remains available when a complete previous window totals zero. |
| Pearson correlation | Pairwise daily levels or changes between consecutive UTC days. Each cell reports its own paired sample count. Fewer than three pairs or either paired input being constant yields an unavailable coefficient. |

## Weekly seasonality and unusual dates (Phase 7)

In **Trend Explorer**, prepare or reopen a saved dataset and choose **View anomalies**. The link `/anomaly-detection?dataset=UUID` reopens the analysis. `GET /api/v1/datasets/{dataset_id}/anomalies` reads one stored snapshot and returns its ID, hash, source, capture warnings, settings, daily components and events. Use the chart selector to inspect trend, weekly seasonality or residuals. Select an event to mark its representative date.

**Weekly profile and eligibility.** Weekday medians use every observed count, including zero, and show a sample count for each weekday. An unobserved weekday has a null median. Method `weekly-stl-mad-v1` fits robust STL with period 7 separately to each uninterrupted run of at least 42 observed UTC days (six weeks). Gaps and shorter runs retain null model outputs. Expected views equal trend plus the seasonal component. The residual is actual minus expected. Detection is retrospective because each fit uses the whole run, including observations later than the day being scored.

**Detection thresholds.** Within each fitted run, center residuals on their median. With usable MAD, the signed score is `0.6744897501960817 × centered residual / MAD`. A flag requires absolute score ≥ 3.5, absolute actual-minus-expected difference ≥ 5 views, and agreement in sign between the difference and centered residual. If MAD is at most `max(1e-8, 64 × ulp(median observed views in the run))`, the robust score is null. The fallback requires both absolute deviations to reach the larger of 5 views or 10% of the absolute expected count, with the same sign check. A flat run has no flags.

**Events.** Consecutive flags in the same direction form one spike or drop. The earliest date with the largest absolute actual-minus-expected difference represents it. Percentage difference is available only for a positive expected value. Coverage, eligible-day count and freshness describe the source data and scoring scope.

Native backend installations should run `uv sync --locked` in `backend/` to install statsmodels and its locked dependencies. Compose installations use `docker compose up --build -d`. The Phase 12 migration head was `0004`.

## Retrospective change points (Phase 8)

Open a saved Explorer dataset, choose **View anomalies → Change points**, or reopen `/anomaly-detection?dataset=UUID&view=change-points`. **Spikes and drops** retains its own view. Switching tabs reuses results already loaded for that snapshot. A marker and its table row open the same before/after evidence. The endpoint `GET /api/v1/datasets/{dataset_id}/change-points` reads the immutable snapshot once and returns its ID, hash, settings, coverage warnings, daily baseline and ordered findings.

**Method.** Policy `weekly-segmented-v1` fits each run of at least 42 consecutive observed UTC dates independently. The input is observed pageviews minus the Phase 7 robust STL weekly component. A centered three-day median protects the fit against isolated extremes, with linear continuation from the filtered interior at each endpoint. The chart retains the original daily observations. Missing days and short runs have no fitted baseline.

Each run starts with one straight line. The detector tests an additive step or a continuous slope change on each eligible date, adding the candidate with the greatest qualifying reduction in residual sum of squares and jointly refitting the terms. Every segment needs 14 observed days, and each run allows at most six boundaries. The minimum effect E is the larger of 8 daily views or 5% of the absolute median adjusted level. A step must reach E, or a slope difference must accumulate E over 14 days. The reduction in squared error must reach both 18% of remaining loss and `0.25 × 14 × E²`. Contributions are rechecked after joint fitting. An alternative type within three days that passes the thresholds and achieves at least 90% of the retained term’s gain produces an ambiguous finding.

**Evidence.** The estimated date is the first day of the new segment. Step levels use the left and right fitted limits at the same boundary date, so their difference isolates the step. For a positive previous fitted level the response also gives percentage change. Slopes measure daily pageviews gained or lost per calendar day. Boundaries are retrospective estimates using data on both sides. The final 13 days of a run have too little follow-up to establish a new segment. Weak or gradual changes can fall below the thresholds.

The existing native install command is `uv sync --locked` from `backend/`; NumPy, previously supplied by statsmodels, is now declared directly. Existing Compose installations use `docker compose up --build -d`. The migration head remains `0004`.

## Forecasting and rolling-origin evaluation (Phases 9–10)

Choose **View forecasting** on a prepared Explorer dataset. The URL `/forecasting?dataset=UUID&horizon=30` and endpoint `GET /api/v1/datasets/{dataset_id}/forecasting?horizon=30` support horizons of 7, 30, 60 and 90 UTC calendar days. Method `rolling-selection-v3` uses the stored daily counts. The response includes the snapshot ID and hash, settings and evidence for each model. Changing the inspected model, origin or nominal band reuses this response and preserves the automatic choice. The chart marks the last training day. Select an evaluation origin to see its cutoff, predictions, actuals and signed errors.

**Forward models.** The origin is the snapshot’s requested end date. Lead 1 is the next UTC day. Weekly seasonal naive cycles the final seven training days in chronological order for the entire horizon. Last-value naive repeats the origin count. Both produce point predictions when eligible. An incomplete final training week makes last-value naive the fallback. A missing origin makes the forward forecast unavailable.

**Origin schedule.** For horizon H, reserve the latest H consecutive complete target days with a preceding calendar day as the holdout. Score each available model on that block separately after selection. If its origin is missing the block remains reserved with unavailable scores. Earlier candidate blocks step backwards H days at a time from the holdout start. If there is no holdout, anchor the grid at the snapshot end. Each origin has an expanding training prefix ending the day before its targets. Compare the five most recent earlier blocks with complete actuals and a complete final training week. Freeze these origins for all enabled candidates before fitting. The response lists missing-data and cap exclusions and any trailing dates after the holdout. Leading days without room for an origin plus H targets are training history only. Forward predictions can be available without any scored windows.

**Accuracy.** Signed error is actual minus prediction. MAE is the mean absolute error in views. RMSE is the square root of the mean squared error in views, pooled over individual predictions across the scored origins. Each origin’s MASE scale is the mean absolute difference between observed training counts exactly seven UTC days apart. Zeros participate in valid pairs. Missing pairs are excluded. MASE averages absolute errors divided by their own origin’s scale. A zero scale or no pairs makes that origin’s MASE unavailable. The aggregate reports the number of predictions with usable scales alongside the total scored. Holdout errors are kept separate from all earlier aggregates.

### Statistical models and selection

| Candidate | Required consecutive days through cutoff | Specification |
| --- | ---: | --- |
| Last-value naive | 1 | Constant at the origin count |
| Weekly seasonal naive | 7 | Repeated final week |
| ETS | 28 | Statsmodels ETS(A,A,A), additive errors, trend and weekly seasonality with heuristic initialization |
| SARIMA | 42 | Statsmodels SARIMAX (1,0,0) × (0,1,0) with period 7 and intercept, an AR(1) on weekly differences |

ETS and SARIMA use the most recent uninterrupted suffix through each cutoff, up to 365 days. Zeros count as observations. Each fit standardizes from its own training data and transforms predictions back into pageviews. Each specification gets one optimization with a 60-iteration limit per origin. Five selection windows, one holdout and one forward refit allow up to 14 ETS and SARIMA fits in total. Fixed specifications keep fit counts independent of the article. Constant runs, unidentifiable SARIMA weekly differences, failed optimization and nonfinite model outputs receive explicit reasons.

**Automatic choice.** Pool MAE across the same dates and lead days at the requested horizon. A failed required fold excludes that model from aggregate ranking, while its successful individual folds remain inspectable. A winner requires at least two shared origins and two eligible candidates. Among models within 1% of the minimum MAE, prefer last-value naive, weekly seasonal naive, ETS, SARIMA, Prophet, then XGBoost, skipping disabled candidates. With a minimum of zero only exact zeros qualify. The runner-up is the lowest-MAE remaining candidate. With too little evidence, use weekly seasonal naive by default if the pre-holdout training prefix ends with a complete week, otherwise last-value naive. When there is no holdout, use the snapshot-end prefix.

**Holdout and refit.** Freeze the choice and specifications before forecasting from the holdout cutoff. Score the reserved block separately, then refit through the snapshot end. If that fit fails, use an available weekly baseline, then the last-value baseline. The response identifies the selected model and the actual forward producer. Each model retains its own errors. A missing final day prevents all forward forecasts. Earlier scores remain inspectable.

### Daily prediction intervals

The nominal 80% and 95% bands are for daily observations. Every point and both ends of each band are floored at zero before scoring and display. The API retains unrounded values.

- **ETS and SARIMA** use symmetric Gaussian prediction limits from Statsmodels' exact additive ETS forecast variance or SARIMA state-space observation forecast variance. They are conditional on fitted parameters. If the variance is unavailable, nonfinite or nonpositive, the point remains available with an interval reason.
- **Both naive models** calibrate each lead separately using historical absolute errors from the last 365 calendar days through the cutoff. A historical forecast needs its own complete input pattern and an observed target by the cutoff. For nominal probability p and n available errors, the symmetric radius is the ordered error at one-based rank `ceil((n+1) × p)`. Both levels require at least 20 errors per lead. Overlapping calibration windows and changes in attention can affect realized coverage.
- **Observed coverage** counts actuals inside the closed bounds divided by predictions with issued bands. Each result reports hits, that denominator, total targets and mean upper-minus-lower width in pageviews. Lead groups are days 1–7, 8–30, 31–60 and 61–90 where applicable. Selection and holdout results are separate. Unavailable intervals never count as misses or remove point errors.

### Advanced models (Phase 15)

Append `&advanced=true` to either forecast URL above. The checkbox updates the URL. Changing the horizon or candidate set requests a new comparison. Inspecting a model, origin or band uses the loaded results. The optional libraries load only on eligible opt-in forecasts. Missing dependencies, gaps that leave too little history, constant runs and failed or nonfinite fits give a candidate-specific reason. Both new models use 56–365 consecutive observed days ending at each cutoff. Zeros are observations. No retrospective adjustments or future actuals enter a fit.

- **Prophet** fits a linear trend with five potential changepoints, prior scale 0.05 and additive weekly seasonality of Fourier order 3. Daily and yearly terms are disabled. L-BFGS uses seed 15, at most 500 iterations, a three-second optimizer timeout and no Newton retry. Gaussian observation bands use the fitted noise scale in views, conditional on the estimated trend and weekly effects. They omit parameter and future trend uncertainty. There is no simulation.
- **XGBoost** uses squared error, 64 histogram trees, depth 3, learning rate 0.08, one CPU thread and seed 15. Each target uses lags 1, 7 and 14, the preceding seven-day mean and weekday sine and cosine. The first 14 days supply history. Each recursive step feeds the nonnegative point back into the next features.
- **XGBoost intervals** use a separate prefix fit on `max(56, n − H − 19)` days of the n-day training tail when at least 20 days remain. From each subsequent target start, initialize lags with the observations through the previous day, forecast recursively and score only targets through the fold cutoff. Apply the naive models’ absolute-error rank per lead. Below 20 errors at a lead, retain the point with an unavailable-band reason. Overlapping errors and a prefix model trained on less history can give wide or miscalibrated bands.
- **Cost and value** use selection folds only. At seven cutoffs including holdout and forward, the advanced candidates add at most seven Prophet and fourteen XGBoost fits. Fit time includes first-use imports, preparation and calibration fits. Prediction time includes recursive calibration predictions and band construction. Selection uses accuracy alone. The MAE change is best advanced minus best original on every frozen fold, with percentage relative to the original only for a positive reference. A negative change means lower error.
- **Frozen reports** store `forecast.advanced`, the inspected model, actual producer, automatic selection, configuration, intervals, costs and scores. The reuse key includes snapshot identity, method version, horizon and advanced mode. Older reports without the flag display as standard. Downloads read only the completed payload.

#### Synthetic fixture results

Run `uv run --locked --extra advanced python -m checks.phase15_check` from `backend/`. These measurements describe a deterministic 168-day fixture on Linux x86-64, Python 3.12, with OMP and OpenBLAS set to one thread. All six models completed five seven-day selection windows (35 targets). Times are wall-clock totals on this run and include cold imports.

| Candidate | MAE (views) | RMSE (views) | Fit ms | Predict ms |
| --- | ---: | ---: | ---: | ---: |
| Last-value naive | 7.943 | 9.914 | 0.30 | 2.13 |
| Weekly seasonal naive | 7.829 | 9.526 | 0.28 | 1.96 |
| ETS | 3.233 | 3.998 | 63.35 | 9.72 |
| SARIMA | 5.684 | 6.684 | 163.79 | 31.09 |
| Prophet | 3.258 | 3.948 | 4841.33 | 73.86 |
| XGBoost | 7.188 | 8.777 | 243.00 | 24.02 |

ETS won. Prophet increased MAE by 0.0245 views (0.76%). Its nominal 80% and 95% bands covered 24/35 and 33/35 with mean widths 9.62 and 14.72 views. XGBoost covered 35/35 at each level with widths 43.35 and 72.08 views. Performance on real articles may differ.

## Trend lifecycle (Phase 11)

Choose **View lifecycle** on a saved Explorer dataset. Reopen `/trend-lifecycle?dataset=UUID` or call `GET /api/v1/datasets/{dataset_id}/lifecycle`. The read-only result includes the snapshot identity/hash, capture warnings, evidence dates and applied thresholds. Method `weekly-lifecycle-v1` describes the selected period retrospectively. All three findings can be read together.

- **Baseline direction.** Use the uninterrupted run ending on the requested end date (minimum 42 days). In its final six consecutive seven-day blocks, compute medians of observed counts minus the Phase 7 weekly seasonal component. The material change threshold is 10 views or 10% of the first median, whichever is larger. Below a starting median of 10 views only the absolute threshold applies and percentage is null. A range across the six medians below the threshold is stable. Growth or decline requires a material net change, at least four of five transitions of one view or more in that direction, and no opposing transition of that size. Other eligible cases are mixed. Phase 8 fits the same already-adjusted final run. A confirmed upward step into the final segment before the last two complete weeks, with their medians less than one view apart, identifies a higher plateau and withholds a continuing-growth label.
- **Spike retention.** Use the latest grouped positive Phase 7 event anywhere in the snapshot. Compare the 14 calendar days immediately before its start and the 14 immediately after its end, within its own uninterrupted run. Both baselines are median weekly-adjusted daily views. The peak is the maximum on that same scale within the event (earliest tie). Retention is (post − pre) / (peak − pre), reported without clipping when peak excess reaches 10 views. Temporary requires absolute retention at most 20% and absolute uplift at most the larger of 5 views or 10% of the nonnegative pre-level. Elevated requires retention at least 30% and uplift at least the larger of 10 views or 10% of the nonnegative pre-level. Overlapping detected events or borderline values yield mixed evidence. An incomplete post window yields insufficient follow-up. Review usable days, missing dates and future days separately. A missing pre-window alone withholds a definitive label.
- **Weekly pattern.** On the same eligible final run as the baseline, take the median STL seasonal component for each weekday. The largest minus smallest weekday median must reach both 5 views and twice the run’s residual median absolute deviation. Constant observations have no material weekly pattern. This measure describes typical within-week variation.

Background growth also contributes to pre/post differences. Retention measures observed uplift over the specified windows and cannot attribute it to the spike. An event may be assessable in an earlier run even when the final run is too short to classify the baseline. Seasonal adjustment, event detection and change dates depend on the saved period.

## Attention half-life and decay (Phase 12)

Open **Trend Lifecycle → Attention decay** on a saved dataset. The latest positive Phase 7 event opens first. Select an event by its start date. The URL `/trend-lifecycle?dataset=UUID&view=decay&event_start=YYYY-MM-DD` restores that spike. The read-only endpoint is `GET /api/v1/datasets/{dataset_id}/decay`, with the same optional `event_start` query parameter. It decomposes the snapshot once, builds event summaries, and fits only the selected window.

**Calendar and baseline.** Method `fixed-baseline-decay-v1` uses weekly-adjusted views throughout. B is the median of 14 complete days immediately before event start in the same run. Day 0 is the earliest maximum adjusted count within the grouped event. Follow-up includes decline inside the event and stops before the next anomaly of either direction or the first missing day, at snapshot end, or at day 42, whichever comes first. The sample count includes day 0. A stable reference requires no overlapping event and both its MAD and absolute difference between the two weekly medians at most max(5 views, 10% of |B|). Peak excess E0 must reach 10 views.

**Observed crossing.** The first observed post-peak date at or below B + E0/2 gives elapsed calendar days. Rebounds stay visible. Failure of a subsequent curve fit leaves this measurement available when the reference and excess are usable.

**Fitted half-life.** Least squares fits B + A exp(−kt) on the observed window with B fixed, A between 0.05 and 3 times E0, and k between 0.001 and 2 per day (up to 150 function evaluations). Report log(2)/k days and identify extrapolation when it exceeds the follow-up. The chart ends any fitted curve on the last included day. The approximate 95% interval uses the local least-squares Jacobian, residual variance with n−2 degrees of freedom, and a Student-t interval on k, inverted into days. It assumes locally linear parameter uncertainty and independent, constant-variance residuals, conditional on the fixed baseline and model. Singular uncertainty or a rate interval reaching zero precludes a finite upper bound and withholds the estimate.

**Reliability rules.** Require seven post-peak days. Withhold a fit when the final seven days have median excess ≥15% of E0 and a range ≤3% of E0 (elevated plateau), or the final three days’ median has declined less than 10% of E0. Reject failed convergence, estimates within 1% of a parameter bound, or RMSE above 15% of E0. These thresholds describe the selected observations. Intervening events and missing days can shorten follow-up, and the estimated half-life can change with the baseline or snapshot period.

Native setup uses `uv sync --locked` from `backend/`. SciPy was already in the statistical stack and is now a direct dependency. Compose uses `docker compose up --build -d`. The Phase 12 migration head was `0004`.

## Saved analyses, reports and exports (Phase 13)

Open a prepared Explorer dataset, an analysis view or a completed comparison and choose **Save report**. Review the articles, dates, title and sections before submitting. Single-topic reports always include Explorer. A decay view carries its selected event, and Forecasting carries the horizon, advanced flag and inspected model. A comparison freezes article order, chart mode and correlation mode. Find jobs in **Reports**, reopen `/reports/{id}`, or use the five recent completed reports on Overview.

**Run.** From the project root, `docker compose up --build -d` starts the worker and applies migrations through `0008` using the existing migration service. To apply the migration separately use `docker compose run --rm --build migrate`. For native development use the [API and worker commands](#native-development).

**Generation.** `POST /api/v1/reports` takes an action UUID, ordered snapshot IDs and settings. It returns a job ID immediately. The same action and request reuse one job. An intentional new save gets a new ID. Each worker claims one job using a PostgreSQL row lock with `SKIP LOCKED`. A token fences final writes. A heartbeat renews a 90-second lease every 20 seconds. Interrupted jobs become eligible at lease expiry, with three attempts per submission or explicit retry. `POST /api/v1/reports/{id}/retry` resubmits a failed job under its original ID and settings. Generation records the current section and publishes the complete payload in one transaction. A section with insufficient observations or a withheld estimate can complete with its reason.

The API retains up to 16 recent analysis results within an 8 MB per-process budget. On submission it can pass matching server-computed sections to the worker, keyed by ordered snapshot IDs and hashes, calculation settings and method versions. Other requested results are calculated from the immutable snapshots. Completed reports embed the source calendars, capture metadata, settings, full numerical results, warnings and linked findings under `crowdpulse-report-v1`. The completed row rejects updates.

**Read and export.** `GET /api/v1/reports` lists recent jobs. `GET /api/v1/reports/{id}` returns status and the frozen document on completion. Use `GET /api/v1/reports/{id}/exports/{format}` with one of the following formats.

| Format | Contents |
| --- | --- |
| `markdown` | Linked findings, dated evidence, units, source limitations and daily observations |
| `json` | Versioned document with full numerical precision, nulls and per-section results |
| `observations` | CSV by snapshot and UTC date. Zero is `0`. A missing count is blank with `missing=true`. |
| `forecast` | CSV for reports that include forecasting. Rows identify forward, selection backtest or holdout, model, origin, lead and nominal bounds. Historical predictions include actuals and signed errors. |

**Offline demonstration.** Open [the synthetic report](http://localhost:5173/reports/demo) with the frontend and API running. The bundled report is independent of PostgreSQL, the worker and Wikimedia. Its first two dates show an observed zero and a gap. The spike crosses halfway on day 1 and settles on a higher plateau. This fixture is labelled in the report and every available download and is excluded from ordinary recent reports. To regenerate the bundled example explicitly, run `uv run python -m app.reporting.demo_source` from `backend/`.

## Verification

Phase 18 passed `python -m checks.phase18_check`, the existing frozen-report check `python -m checks.phase13_check`, TypeScript and the production build. The shape fixture was repeated after fixing fractional-second capture ordering. In a fresh native PostgreSQL database migrated through `0008`, `python -m checks.phase18_check --postgres` verified that adding a reference leaves an earlier result intact. The worker, reopening, Markdown and JSON checks ran with reranking and provider access blocked. Use only an empty disposable database for this optional synthetic integration check. Live reference collection, live Wikimedia and GDELT access, Compose startup, browser interaction and continuous scheduling remain unverified.

Phase 17 passed `python -m checks.phase17_check` on five synthetic calendars, TypeScript and the production build. On an isolated empty native PostgreSQL instance migrated through `0007`, `python -m checks.phase17_check --postgres` exercised the resolver, cache, snapshot and publication paths with mocked Wikimedia HTTP responses. Run that optional check only against a disposable empty database because it writes synthetic rows. The first cutoff evaluated two of three distinct entries after redirect deduplication. A repeat skipped the same key. A subsequent complete provider failure kept the earlier publication visible as stale. Reading results, selecting subsets in memory and opening the linked datasets made zero provider calls.

One live exact-title lookup for “Python (programming language)” timed out after six seconds. No live pageview or full catalogue refresh followed. The scheduled worker loop, Compose startup and browser interactions were not exercised in this phase.

Phase 16 passed `python -m checks.phase16_check` (synthetic ArticleList responses), the existing `python -m checks.phase13_check`, TypeScript and the production build. In isolated native PostgreSQL, migrations through `0006`, an 84-day fixture snapshot, two explicitly submitted phrases, one worker claim and report reopening passed. With GDELT disabled after the second search, the worker and JSON/Markdown downloads preserved the revised investigation, including both ranked links and the retrieval time. No provider calls occurred during saving or export.

One live ArticleList request for “Python programming” covering 2026-12-04 through 2026-12-10 UTC timed out. Live GDELT results and historical coverage remain unverified. Live Wikimedia, Compose startup and browser rendering were not exercised in this phase.

Phase 15 passed the focused Phase 9, 10, 13 and 15 checks, frontend TypeScript and production build. The synthetic checks changed holdout actuals, checked recursive features, nested intervals and short history. A separate 105-day synthetic snapshot on native PostgreSQL passed the advanced FastAPI forecast and report paths. One worker claim reused the stored result. Reopening and JSON, Markdown and forecast CSV downloads succeeded with refitting blocked. The CSV had 294 rows. Live Wikimedia access, Compose startup and browser rendering remain unverified. Worker recovery was last exercised in the [Phase 14 validation record](docs/release-validation.md). The notes below record what had been exercised at the end of each earlier phase.

Phase 13 passed `python -m checks.phase13_check` from the backend environment, `npm run typecheck` and `npm run build`. The focused check exercised the actual HTTP read/export routes with a frozen in-memory row and the bundled demo. It verified missing and zero values, a withheld half-life, and matching JSON, Markdown and observation CSV while analytical and provider calls were disabled. A separate frozen forecast fixture checked CSV evaluation types, bounds, model roles and empty forward actuals. PostgreSQL and a local preview were unavailable. The migration chain, worker claim/completion/recovery, duplicate submissions and browser rendering/downloads remain unverified in a running stack.

Phase 12 passed both deterministic fixture families in `python -m checks.phase12_check`, frontend TypeScript checking and the production build. Known event windows isolated the crossing and fit arithmetic. The four-day decay met the preset 0.02-day tolerance, while the plateau retained its crossing and withheld the model estimate. A gap stopped the fit after four follow-up days. PostgreSQL and the local preview were unavailable, leaving stored-snapshot requests and visual event switching unverified.

Phase 11 passed the two fixture families in `python -m checks.phase11_check`, TypeScript checking and the frontend production build. Checks covered coexistence of growth, weekly seasonality and a temporary spike, plateau retention, incomplete follow-up, gaps, flat counts and an unavailable retention denominator. PostgreSQL and the local preview were unavailable, so stored-snapshot execution and browser rendering remain unverified.

Phase 10 passed both focused checks (`python -m checks.phase10_check` from the backend environment), TypeScript checking and the production build. Changing a reserved actual left selection and holdout predictions and intervals fixed. Real ETS and SARIMA fits produced nested intervals on the trend fixture. Checks also covered hand-calculated coverage and widths and the exclusion of candidates with insufficient training. PostgreSQL and the local preview were unavailable, so the stored-snapshot endpoint and browser rendering remain unverified.

Phase 9 passed both deterministic fixtures (`python -m checks.phase9_check` in the backend environment), frontend TypeScript checking and the production build. The fixtures covered repetition beyond seven days, held-out actual changes, pooled errors and training-only scales, missing data, fallback and holdout separation. PostgreSQL and the local preview were unavailable, so the stored-snapshot endpoint and browser interactions remain unverified.

Phase 8 passed both deterministic fixtures (`python -m checks.phase8_check` from the backend environment), frontend type checking and the production build. The preset boundary tolerance was two days. Increasing the fit-improvement threshold once from 18% to 21% retained the same estimated step date. PostgreSQL and the local preview were unavailable, leaving the stored-snapshot route and browser interaction unverified.

For Phase 7, both deterministic checks passed (`python -m checks.phase7_check` from the backend environment), as did frontend type checking and the production build. The stored-snapshot endpoint and browser rendering were unverified.

Phase 6 passed two focused comparison fixtures (`python -m checks.phase6_check` from the backend environment), frontend type checking and the production build. PostgreSQL and the local preview were unavailable, so the stored-snapshot endpoint and browser reload were unverified. Live Wikimedia requests were not exercised.

Phase 5 checks (12 December 2026):

| Check | Result |
| --- | --- |
| Four focused in-memory analytics checks | Passed: complete summaries/growth; missing vs zero and broken moving-average windows; short history/zero baseline; empty/constant/all-zero and tied peaks |
| Backend import with Explorer route | Passed |
| Frontend TypeScript check and production build | Passed; Plotly is emitted as a separate lazy-loaded bundle |
| Brief visual smoke check | Unverified: local Vite started, but the browser could not reach its loopback server; no rendered chart was verified |
| Migrations, real database cache reuse/extension and snapshot save/reopen/immutability | Unverified: PostgreSQL and Docker remain unavailable |

Run the labelled analytics fixtures with `uv run python -m checks.phase5_check` from `backend/`. They are isolated checks, never production fallback values. No Phase 3 provider or Phase 4 preparation checks were repeated, and no browser automation suite, benchmarks or CI were added. Vite reports the expected large-chunk advisory for the lazy Plotly bundle.

Prior Phase 4 preparation/import/frontend checks passed. Outstanding infrastructure gaps remain: Phase 3's live Wikimedia request timed out, and actual PostgreSQL cache uniqueness/reuse/extension, migration execution and immutable snapshot persistence have not been verified in this environment. No timeouts were increased to make verification pass.

## Data conventions and limitations

- Daily observation dates represent **UTC calendar days**.
- Pageviews are **counts, not unique visitors**.
- Missing data differs from zero; unavailable numeric values use `null`.
- Public attention does not equal sentiment, sales or product usage.

Overview displays live backend/database readiness with loading, unavailable and manual retry states. Trend Explorer supports topic selection, historical retrieval, quality summaries, immutable snapshots and descriptive charts/metrics. Discover opens saved ranking snapshots. Live analysis uses retrieved observations. The explicitly labelled Reports demo uses synthetic observations.

The worker runs discovery alongside saved-report generation.

This version supports **English Wikipedia articles only**. Selecting a topic does not guarantee sufficient historical pageviews. Redirect resolution identifies the canonical article; it does **not** aggregate pageviews from redirects or previous titles. Saved metadata is refreshed on explicit resolution, not automatically on page reload. A topic selection can finish saving even if the browser cancels after the request reaches the server; repeating it still reuses the same topic ID.

Pageview retrieval uses the saved current canonical title and records it exactly. Re-resolving a renamed article creates a separate source series on its next retrieval; older-title observations stay separate and are not relabelled or silently merged. Historical title stitching, redirect aggregation, imputation and cache-history versioning remain out of scope. Descriptive metrics and charts are not forecasts or evidence of sentiment, sales or product usage.
