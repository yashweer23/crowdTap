crowdTap
Did attention return to normal after a spike, or did it settle at a higher level? crowdTap helps you investigate questions like this using daily pageviews from English Wikipedia. Pick an article and a date range to explore its history, compare it with other topics, or forecast daily views. Each analysis starts from an immutable snapshot, so you can reopen the observations behind a finding even after the source data changes.
Try the sample report
With the frontend and API running, open the synthetic demo report. It works without a Wikipedia request, database connection, or report worker.

In this 95-day example, excess attention falls below half its peak on day one, then settles above the earlier baseline. The report shows the observed crossing and explains why it withholds a fitted half-life. Open Sources and observations or download the observations CSV to see how the same report preserves both a measured zero and a missing day.
Run locally
Install Git and Docker with Compose v2. From a terminal, run:
git clone https://github.com/yashweer23/crowdTap.git
cd crowdTap
cp .env.example .env
In PowerShell, use Copy-Item .env.example .env for the last command. Set POSTGRES_PASSWORD in .env to a password of your choice, then start the application:
docker compose up --build -d
Compose starts PostgreSQL, applies the migrations, and starts the API, worker, and frontend. Open the app, interactive API docs, or readiness check. To stop the services and keep your saved data, run docker compose down.
Walk through an investigation
1. In Trend Explorer, search for Python and select Python (programming language). This keeps the language and the animal distinct.
2. Choose January 1 through April 4, 2020, load the pageviews, and select Prepare dataset. Check the coverage and save the snapshot URL.
3. Open View anomalies to inspect unusual dates against the article’s weekly pattern. If the period contains a positive spike, open Trend Lifecycle to see whether attention returned to its earlier baseline.
4. Choose Save report and review the included sections. Reopen the completed report from Reports to download the findings and the observations behind them.
Creating a dataset requires access to Wikimedia for article resolution and any uncached observations. Reopening a saved dataset or downloading a completed report uses the stored data.
What you can investigate
Question	Where to look
Which article drew the most attention over the same dates?	Compare aligns two to five articles. Switch between daily counts, change from each article’s baseline, and share of the selected articles’ pageviews.
Was a jump unusual for that weekday, and did it last?	Anomaly Detection identifies spikes, drops, and sustained changes. Trend Lifecycle shows baseline direction, spike retention, and decay evidence.
Which forecast held up on historical data?	Forecasting compares naive baselines, ETS, and SARIMA, with optional Prophet and XGBoost. Inspect rolling backtests, a separate holdout, and observed prediction-interval coverage.
What was being reported around a spike?	Event Intelligence searches GDELT for headlines near the peak and records the query, dates, and matching evidence. Coinciding coverage alone cannot establish a cause.
Which monitored topics are gaining attention?	Discover ranks spikes and sustained momentum across 12 articles in technology, film, sports, and business. Find similar patterns compares a saved trajectory with earlier 14- or 28-day episodes.


Data and reproducibility
Daily counts measure article views on UTC calendar days. One person can generate multiple views. Each series uses the article title recorded at retrieval. Redirect traffic and earlier titles can have separate counts. Missing days remain missing throughout preparation and export.

Each snapshot stores the requested calendar, source, coverage, and a content hash. A saved report freezes its settings and results for Markdown, JSON, and observations CSV downloads. Reports that include a forecast also offer a forecast CSV with backtest, holdout, and forward predictions identified separately.
Built with
The React and TypeScript frontend uses Plotly for interactive charts. FastAPI handles retrieval and analysis. PostgreSQL stores the pageview cache, snapshots, and reports, and backs the worker used for report generation and discovery refreshes.

For implementation details, see the analytics modules, database migrations, and [release validation record](docs/release-validation.md).
