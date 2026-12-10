# EGP Value Pipeline — Project Plan

> Status: **v4, serving stack changed to MotherDuck + Evidence** · Phase: phase 1 done and merged into develop, awaiting approval for phase 2 · Last updated: 2026-12-09
>
> Decisions taken: **Airflow** for orchestration · **MotherDuck** (hosted DuckDB, free plan) is the prod warehouse, so **DuckDB is the only SQL dialect** (local dev, CI and prod) · **Evidence** builds the dashboard as a static site on **GitHub Pages** (public repo) · **derived gold history** where daily gold in EGP isn't available · quote currencies **USD, EUR, GBP, SAR, AED, CNY**.
>
> Why v4 dropped BigQuery and Looker Studio (2026-12-09): activating Google Cloud billing from Egypt requires a $30 prepayment and Egyptian tax registration, which is not reasonable for a personal project. The BigQuery sandbox (no billing) deletes tables and partitions after 60 days and blocks DML, which breaks the historical data and incremental loads. MotherDuck's free plan needs no card.

## Working agreement (standing rules)

Every agent working on this repo, in Claude or in VS Code, follows these rules.

1. **One phase at a time.** Work only on the current phase from section 10. Never start the next phase until Ali explicitly says to continue.
2. **Reporting.** Send short progress reports during a phase (what's done, what's next, any blockers). At the end of each phase, send a full summary of everything built, every step taken and how to verify it, then stop and wait for Ali's review and approval.
3. **A commit message after every phase**, following Conventional Commits (`feat:`, `test:`, `docs:`, `chore:`, `fix:`, `refactor:`), with a short body listing the changes.
   - **Tests are committed first, then the implementation** (from 2026-12-10). A `test:` commit holds the tests and fixtures once they are written, and a following `feat:`/`fix:` commit holds the code that makes them pass. The history then shows red before green. CI on the tests-only commit is expected to be red, so push both commits together to keep the pushed head green.
4. **Git flow.**
   - `main`: only tested, accepted work. Never commit directly to it.
   - `develop`: the integration branch where phases are tested together.
   - `feature/phase-N-<short-name>`: one branch per phase, created from `develop`, merged back into `develop` only when the phase is tested and accepted.
   - `develop` merges into `main` only when the work is fully tested and accepted by Ali. Each merge to `main` gets a version tag (`v0.1.0`, ...).
   - **Ask Ali before any merge or push**, and before creating branches or committing unless Ali has already said to go ahead.
5. **Production-ready, portfolio-quality code**, written to show interviewers:
   - **TDD**: write the failing test first, then the code, for every layer (section 6).
   - Fully typed (mypy strict), linted and formatted (ruff, sqlfluff), enforced by pre-commit.
   - CI (GitHub Actions) runs lint, types, tests and `dbt build` on every push. A phase isn't done until CI is green.
   - Docstrings and READMEs a reviewer can follow, clear error messages and structured logging.
   - No dead code, no hard-coded secrets or machine-specific paths. All config comes from env vars.
   - Small, focused commits.
6. **Agents and models.** Use Opus for big tasks and sub-planning, and Sonnet for simpler, well-specified tasks.
7. **Parallel agents only where safe.** Split work across parallel subagents only when each one owns a separate set of files, so no two agents ever edit the same file.

---

## 0. Phase 0 findings (real data coverage, probed 2026-12-09)

Full report: `docs/phase0/coverage.md` and `coverage.json`. All 4 sources were reachable, and 30 of 31 checks passed.

| Source | Real coverage | What it means for the plan |
|---|---|---|
| **Frankfurter v2** | USD, GBP, SAR, CNY from **1994-03-24**, AED from 1996-04-11, EUR from 1999-01-01, through today. About 8–10k rows per currency. EGP comes from 30 providers, including the Central Bank of Egypt (CBE) | Fiat history fully covers both floats. **5 of 33 yearly calls got HTTP 429 (rate limited)**, so the ingester needs pauses between calls and retries that honor `Retry-After` |
| **currency-api** | Files start on **2024-03-02** and are complete since (100% of 66 sampled dates). XAU, XAG, BTC and ETH are present. 339 codes per file | Daily gold and crypto in EGP only exist from March 2024, so the 2024 float (2024-03-06) is just covered. The 2016 float needs the gold fallback |
| **Gold USD history** (freegoldapi) | `worldbank` rows: **monthly, 1960 to 2024-12**. `yahoo_finance` rows: daily, 2025-01 to **2026-02-20, then the feed stops** | The fallback is confirmed. Use only the monthly World Bank rows for **1994-01 to 2024-02**, as a one-time load. The 10 months where it overlaps with currency-api (2024-03 to 2024-12) let us test the derived values against observed ones |
| **World Bank** | All 6 indicators complete from 1960 (unemployment from 1991) **through 2025**, with no null years. Last updated 2026-11-11 | Fine as planned. `PA.NUS.FCRF` (official EGP per USD, yearly average) becomes a **cross-check test** for Frankfurter's yearly average |

**The story is visible in the data already** (EGP per USD from Frankfurter): 8.86 on 2016-11-02, then **15.11** two days later. 30.89 on 2024-03-05, then **49.49** two days later. **54.01** on 2026-12-08. CPI (2010=100) went from 178 in 2016 to 624 in 2024.

---

## 1. Goal and story

A daily batch ELT pipeline that tells one story: **how the Egyptian pound lost value through the 2016 and 2024 floats, and what held value instead** (USD, gold, crypto), in both **nominal and real (inflation-adjusted)** terms.

The pipeline must show, end to end: ingestion, orchestration, dimensional modeling, incremental loads, idempotent reruns, historical backfills, tests at every layer, and a public dashboard.

### Data sources

| Source | What we take | Grain | Call pattern | Role |
|---|---|---|---|---|
| **Frankfurter API v2** (`api.frankfurter.dev/v2/rates`) | EGP vs USD, EUR, GBP, SAR, AED, CNY | Daily (business days), history to 1994 | **One call per date range** (`from`, `to`, `base`, `quotes`) | **Source of truth for fiat FX** |
| **fawazahmed0 currency-api** (jsDelivr CDN, `@{date}/v1/currencies/egp.json`) | Gold (XAU), silver (XAG), BTC, ETH | Daily, recent years only | **One call per date** | Daily metals and crypto. Its fiat rates are ignored where Frankfurter has them |
| **Gold price history in USD** (`freegoldapi.com/data/latest.json`, only its `worldbank` rows; World Bank Pink Sheet as backup) | Gold price in USD per troy ounce | Monthly, 1960 to 2024-12 | One call returns the whole history | **One-time historical load** for gold from 1994-01 to 2024-02, before currency-api starts |
| **World Bank API v2** (`/country/EGY/indicator/{code}`) | GDP (current USD), CPI inflation %, CPI index, unemployment %, population | Yearly | One call per indicator returns all years | Macro context and the CPI deflator for real returns |

No API keys are needed for any source.

### Gold fallback (decision 3)

currency-api only has daily history for recent years, so it can't show gold through the 2016 float. For older dates:

`gold_egp = gold_usd (monthly) × average USD/EGP for that month (from Frankfurter)`

- The derived series is **monthly** and lives in `fct_monthly_asset_price` with `is_derived = true`. We never pretend it is daily.
- From the first date currency-api has XAU, its observed daily price wins. A dbt test checks that the derived and observed values agree within a tolerance (for example 3%) in the months where both exist, which validates the method.

---

## 2. Architecture and data flow

```
           ┌───────────────────────────── Apache Airflow 3 (Docker) ─────────────────────────────┐
           │                                                                                      │
Frankfurter│─► extract ─► validate (pydantic) ─► land raw JSON (data/raw) ─► load raw.* table ────┐ │
currency-api─► extract ─► validate ─────────────► land raw JSON ───────────► load raw.*  ───────┤ │
gold USD  ─│─► extract ─► validate ─────────────► land raw JSON ───────────► load raw.*  ───────┤ │
World Bank │─► extract ─► validate ─────────────► land raw JSON ───────────► load raw.*  ───────┤ │
           │                                                                                    │ │
           │        Airflow Assets fire when raw tables update ──► dbt build (Cosmos task group)◄┘ │
           │                     staging ─► intermediate ─► marts (star schema) ─► analytics        │
           └────────────────────────────────────────────────────────────────┬───────────────────────┘
                                                                            ▼
            MotherDuck (prod, hosted DuckDB)  ──►  Evidence build (GitHub Actions)  ──►  GitHub Pages
            DuckDB file (local dev + CI)          same dbt project, same SQL dialect
```

**Layers**

1. **Extract**: small Python clients, one per source, with retries and backoff. They return validated pydantic objects. Anything that doesn't match the contract fails loudly.
2. **Land (bronze)**: raw API responses are written unchanged as JSON to `data/raw/{source}/{partition}.json` on the machine running Airflow. Raw files are immutable, so we can re-load without calling the APIs again.
3. **Load (raw schema)**: flattened rows go into `raw.<source>_*` tables with a data-date column and metadata columns (`_source`, `_partition_key`, `_ingested_at`, `_request_url`, `_payload_hash`). One writer serves both targets, because MotherDuck is DuckDB: **delete-then-insert for the partition key inside one transaction**, so a rerun replaces exactly that slice. The target is a connection string: a local file (`data/warehouse/egp.duckdb`) or `md:egp` for MotherDuck.
4. **Transform (dbt)**: staging (rename, cast, one model per raw table), intermediate (union sources, apply precedence, forward fill, derive historical gold), marts (star schema), then analytics marts shaped for the dashboard.
5. **Serve**: an Evidence project in `dashboard/` queries the `analytics` schema at build time and bundles the results into a static site. A GitHub Actions workflow rebuilds it daily after the pipeline run and publishes it to GitHub Pages. Viewers never touch the database.

**Why ELT**: Python does as little as possible (fetch, validate, land, load). All business logic lives in dbt SQL, where it is versioned, tested and documented in one place.

---

## 3. Tool per pipeline step (with reasoning)

| Step | Tool | Why |
|---|---|---|
| Language and env | **Python 3.12 + uv** | Fast, one lockfile, same behavior on Windows, Linux and Docker |
| HTTP | **httpx + tenacity** | httpx is easy to mock with `respx`, and tenacity gives retries with backoff on 429/5xx |
| Contracts | **pydantic v2** | One model per API response is both the validator and the documentation |
| Raw landing | **pathlib** (standard library) | Raw files live in `data/raw/` next to Airflow. No cloud bucket is needed, so no extra library |
| Orchestration | **Apache Airflow 3.x** (official Docker image, docker compose) | Industry standard. TaskFlow API keeps DAGs as plain Python, **Assets** give data-aware scheduling (dbt runs when raw data lands), and backfills are available from the UI, CLI and REST API |
| dbt in Airflow | **Astronomer Cosmos** (`DbtTaskGroup`) | Turns each dbt model and its tests into Airflow tasks, so a failed model is visible and retryable on its own instead of one opaque `dbt build` task |
| Warehouse (prod) | **MotherDuck** (free plan, no card) | Hosted DuckDB: the same engine and SQL as dev and CI. 10 GB storage and 10 compute hours a month are free, far above what we need |
| Warehouse (dev/CI) | **DuckDB** | No credentials, runs in milliseconds, so every test and CI run is free and offline |
| Transform | **dbt-core** + **dbt-duckdb** (plus dbt-utils, dbt-expectations) | One dbt project, one adapter, one SQL dialect. The `dev` target is a local file and `prod` is `md:egp`. Incremental models, unit tests, data tests, model contracts, docs and lineage |
| Dashboard | **Evidence** (open source, SQL + Markdown) on **GitHub Pages** | Dashboard pages are code in Git, reviewed and tested like the rest. The build bundles query results into a static site, so it is free to host, fast, and needs no database connection for viewers |
| Packaging | **Docker + docker compose** | One command brings up Airflow anywhere. Airflow doesn't run natively on Windows, so Docker is required for it |
| Quality gates | **ruff, mypy, pytest, sqlfluff, pre-commit** | Lint and type errors are caught before tests run |
| CI | **GitHub Actions** | Lint, unit tests, DAG tests, `dbt build` on DuckDB with fixture data, Docker image build, Evidence build. A second workflow rebuilds and deploys the dashboard daily |
| Task runner | **just** (justfile) | Works on Windows (`winget install just`), unlike `make` |

### Important MotherDuck note

We stay on the free **Lite** plan **without a credit card**, which keeps the bill at $0 by design: MotherDuck can't charge overages when there is no card. Access uses a **token** in the `MOTHERDUCK_TOKEN` env var (in `.env` locally, a GitHub Actions secret for the dashboard build). It is never committed.

---

## 3a. What each tool does, step by step (plain-language guide)

This section is for reading the plan without already knowing the tools. It follows one day of data from the internet to the dashboard and explains what each tool does at that step, why it's there, and what you'd see if you opened it.

### Step 1: Fetch the data (Python + httpx + tenacity)

- **Python** is the programming language for all the custom code. We write one small "client" per data source: a Python module that knows that source's web address and how to ask for one day or a date range.
- **httpx** is the library that actually sends the request over the internet and gets the answer back, like a browser does, but from code.
- **tenacity** handles bad luck. Free APIs sometimes time out or say "too many requests". tenacity automatically waits and tries again (1 s, then 2 s, then 4 s...) before giving up, so one network hiccup doesn't fail the whole night.
- **What you'd see**: a function like `fetch_rates(start="2024-03-01", end="2024-03-08")` that returns a list of rates.

### Step 2: Check the data is what we expect (pydantic)

- **pydantic** lets us describe, in Python, exactly what a valid API answer looks like: "a `date` that is a real date, a `rates` dictionary where every value is a positive number".
- Every response is checked against this description, called a **contract**. If the API changes a field name or sends text where a number should be, the pipeline stops with a clear error instead of quietly loading garbage.
- **Why it matters**: bad data caught at the door is much cheaper to fix than bad numbers discovered on the dashboard weeks later.

### Step 3: Keep an untouched copy (raw JSON files)

- The API answer is saved **exactly as received** as a JSON file, one file per source per day, for example `data/raw/frankfurter/2024-03-06.json`.
- **Why it matters**: if we find a bug in our transformation logic later, we can rebuild everything from these files without calling the APIs again. It's the pipeline's receipt box.

### Step 4: Load into the warehouse (MotherDuck in prod, DuckDB locally)

- A **data warehouse** is a database built for analysis: it's very fast at questions like "average USD price per year since 1994" over millions of rows.
- **DuckDB** is a tiny warehouse that is just one file on your computer. We use it for development and tests because it needs no internet, no account and no cost.
- **MotherDuck** is DuckDB hosted in the cloud. It's where the real data lives, and it's what the dashboard build reads. Because it *is* DuckDB, the exact same SQL runs on your laptop, in CI and in prod: switching is one connection string (`data/warehouse/egp.duckdb` vs `md:egp`).
- At this step, Python flattens the JSON into rows and loads them into **raw tables** (one per source). Each day's data is a **partition** (a labeled slice of the table). Reloading a day **replaces** that slice instead of adding a second copy. That property is called **idempotent**: running it once or ten times gives the same result.

### Step 5: Transform into clean, useful tables (dbt)

- **dbt** (data build tool) runs SQL inside the warehouse to turn raw tables into clean ones. Each table is one `.sql` file containing a `SELECT` statement, and dbt figures out the right order to build them.
- It works in layers:
  - **staging**: tidy each raw table (rename columns, fix types). One staging model per source.
  - **intermediate**: combine sources, apply rules such as "Frankfurter wins", fill weekends with Friday's rate, and derive old gold prices.
  - **marts**: the final **star schema** (explained in section 5) and the dashboard-ready tables.
- dbt also **tests** the data (for example "no duplicate dates", "every price is above zero"), generates a **documentation website** with a lineage graph showing which table feeds which, and supports **incremental** models that only process new days instead of rebuilding 30 years every night.
- **Why it matters**: all business logic is readable SQL in Git, tested, and documented in one place.

### Step 6: Run everything on a schedule, in the right order (Apache Airflow)

- **Airflow** is the "conductor". It knows the steps, their order, and when to run them. Each pipeline is a **DAG** (a flowchart of tasks written in Python): fetch → validate → save → load → dbt.
- Every morning at 06:00 Cairo time it starts the run for **yesterday's date**. If a task fails, it retries, and if it still fails the run turns red in the web UI with the logs one click away.
- **Backfill** means asking Airflow to run the pipeline for past dates, for example "every day of 2016". Airflow creates one run per date and runs a few at a time.
- **Assets** are Airflow's way of saying "when this raw table is updated, start the dbt DAG", so dbt runs only when there's new data.
- **Cosmos** is a plugin that shows each dbt model as its own Airflow task, so you can see exactly which table failed and rerun just that one.
- **What you'd see**: a web page at `localhost:8080` with every DAG, a green/red grid of past runs, and logs for each task.

### Step 7: Package it so it runs anywhere (Docker + docker compose)

- **Docker** packs the code, Python, Airflow, dbt and every library into one **image**, like a sealed lunchbox. Anyone with Docker can run the exact same thing, whatever their computer.
- **docker compose** starts several containers together with one command (`docker compose up`): Airflow's web server, scheduler and helpers, plus the small **Postgres** database Airflow uses to remember its own run history (not our data).
- **Why it matters for you**: Airflow doesn't run natively on Windows. Docker Desktop (with WSL2) makes it run on your laptop exactly as it would on a Linux server.

### Step 8: Show the story (Evidence + GitHub Pages)

- **Evidence** is an open-source dashboard tool where each page is a Markdown file with SQL queries and chart components in it. It lives in the repo, so dashboard changes are reviewed and tested like code.
- It reads only the final **analytics** tables, which are already joined and shaped for charts, so the pages stay simple.
- At **build time** it runs those queries against MotherDuck and bundles the results into a **static website**. Filters and dropdowns still work, because the data travels with the page and runs in the viewer's browser.
- A GitHub Actions workflow rebuilds the site every morning after the pipeline run and publishes it to **GitHub Pages**, GitHub's free website hosting.
- **Why it's here**: it's free, needs no server or live database connection, loads fast, and gives a public link you can put on your CV or LinkedIn.

### Supporting tools (used at every step)

| Tool | What it does in plain words |
|---|---|
| **pytest** | Runs our automated tests. Each test is a small Python function that sets up an input, runs our code and checks the output. |
| **respx** | Fakes the internet for tests: "when the code calls this URL, pretend the API answered with this saved file". Tests stay fast and work offline. |
| **uv** | Installs the exact Python version and libraries the project needs, from one lockfile, so your machine, CI and Docker all match. |
| **ruff** | Checks code style and common mistakes, and formats the code automatically. |
| **mypy** | Checks types (for example passing text where a date is expected) before the code runs. |
| **sqlfluff** | Like ruff, but for the SQL files in dbt. |
| **pre-commit** | Runs ruff, mypy, sqlfluff and a secret scanner automatically every time you commit, so problems never reach GitHub. |
| **GitHub Actions** | Runs all the checks and tests on GitHub's machines for every push, and shows a green tick or red cross on the commit. |
| **just** | A shortcut menu: `just test` instead of remembering a long command. |

### Words you'll see a lot

| Term | Meaning |
|---|---|
| **ELT** | Extract, Load, Transform: load raw data first, then clean it inside the warehouse with SQL. |
| **Partition** | A slice of a table for one date (or month, or year), which can be replaced on its own. |
| **Idempotent** | Running the same job again gives the same result, with no duplicates. |
| **Incremental load** | Only process new or changed dates instead of rebuilding everything. |
| **Backfill** | Running the pipeline for past dates to fill in history. |
| **Star schema** | A table layout with one central table of numbers (a **fact** table) surrounded by descriptive tables (**dimensions**) such as dates and assets. |
| **Data contract** | A written, checked description of what data must look like. |
| **TDD** | Test-driven development: write a test that fails first, then write just enough code to make it pass. |

---

## 4. Folder structure

```
currency-pipeline/
├── README.md                      # what it is, quickstart, dashboard link, screenshots
├── pyproject.toml / uv.lock       # one Python project, pinned deps
├── justfile                       # just test | just test-dags | just dbt-build | just up | just backfill ...
├── .env.example                   # every config value, no secrets committed
├── docker-compose.yml             # airflow api-server, scheduler, dag-processor, triggerer, postgres (metadata)
├── docker/
│   └── airflow.Dockerfile         # apache/airflow:3.x + our package + dbt + cosmos
├── .github/workflows/ci.yml
├── docs/
│   ├── PLAN.md                    # this document
│   ├── architecture.md
│   ├── setup_motherduck.md        # account (free Lite plan, no card), token, database
│   ├── data_dictionary.md         # generated from dbt docs
│   └── adr/                       # 0001-airflow, 0002-motherduck-evidence, 0003-gold-fallback ...
├── src/egp_pipeline/              # plain Python, no Airflow imports (testable on Windows natively)
│   ├── config.py                  # pydantic-settings, reads env vars
│   ├── sources/                   # API clients (extract only)
│   │   ├── base.py                # shared HTTP client, retries, rate limiting
│   │   ├── frankfurter.py
│   │   ├── currency_api.py
│   │   ├── gold_history.py
│   │   └── world_bank.py
│   ├── contracts/                 # pydantic models per API response
│   └── load/
│       ├── raw_store.py           # land raw JSON in data/raw/
│       └── duckdb_writer.py       # one writer: local DuckDB file or md:egp
├── dags/                          # thin Airflow wrappers that call src/
│   ├── egp_fx_daily.py
│   ├── egp_metals_crypto_daily.py
│   ├── egp_gold_history_load.py
│   ├── egp_macro_yearly.py
│   ├── egp_fx_historical_load.py  # manual, params start/end, chunks by year
│   ├── egp_dbt_build.py           # Cosmos task group, scheduled on raw Assets
│   └── common/                    # default_args, asset definitions, callbacks
├── dbt/
│   ├── dbt_project.yml / profiles.yml (env-driven: dev=local duckdb file, prod=md:egp) / packages.yml
│   ├── seeds/                     # assets.csv, economic_events.csv, indicators.csv, sources.csv
│   ├── models/
│   │   ├── staging/{frankfurter,currency_api,gold_history,world_bank}/
│   │   ├── intermediate/
│   │   ├── marts/core/            # dims + facts
│   │   └── marts/analytics/       # tables the dashboard reads
│   ├── macros/
│   └── tests/                     # singular SQL tests
├── tests/
│   ├── fixtures/                  # recorded API responses (JSON)
│   ├── unit/                      # clients, parsing, config
│   ├── contract/                  # pydantic contracts vs fixtures (+ opt-in live checks)
│   ├── integration/               # loads into temp DuckDB, idempotency
│   ├── dags/                      # DAG import, structure and task tests (run inside Docker)
│   └── e2e/                       # one date through extract → load → dbt on DuckDB, no network
├── dashboard/                     # Evidence project: pages/*.md, sources, package.json
├── .github/workflows/dashboard.yml  # daily Evidence build + GitHub Pages deploy
└── data/                          # gitignored: raw/ and warehouse/egp.duckdb
```

**Key design choice**: all logic lives in `src/egp_pipeline` with **no Airflow imports**. DAG files are thin wrappers. This keeps most of the code testable natively on Windows, and leaves only DAG-structure tests needing the Airflow container.

---

## 5. Star schema

All facts join through a shared `dim_date`, which lets daily, monthly and yearly grains sit side by side.

```
                         dim_date
                   ▲         ▲          ▲
                   │         │          │
 dim_asset ◄─ fct_daily_   fct_monthly_  fct_yearly_macro ─► dim_indicator
             asset_price   asset_price         │
                   │         │                 │
                   └────► dim_source ◄─────────┘

          dim_economic_event (float dates) ──► joined to dim_date
```

### Dimensions

| Table | Grain | Key columns |
|---|---|---|
| `dim_date` | one row per calendar day, 1994-01-01 to today+1y | `date_key` (YYYYMMDD int), `date`, `year`, `quarter`, `month`, `month_start`, `iso_week`, `day_of_week`, `is_weekend`, `is_month_end`, `is_year_end`, `era` (`pre_2016_float`, `2016_to_2022`, `2022_to_2024`, `post_2024_float`) |
| `dim_asset` | one row per asset (seed) | `asset_key`, `code` (USD, EUR, GBP, SAR, AED, CNY, XAU, XAG, BTC, ETH), `name`, `asset_class` (fiat / precious_metal / crypto), `unit` |
| `dim_source` | one row per source (seed) | `source_key`, `name`, `base_url`, `grain`, `precedence` (Frankfurter = 1) |
| `dim_indicator` | one row per World Bank indicator (seed) | `indicator_key`, `wb_code`, `name`, `unit` |
| `dim_economic_event` | one row per event (seed) | `event_key`, `event_date`, `name` (2016-11-03 float, 2022 devaluations, 2024-03-06 float), `description` |

### Facts

| Table | Grain | Measures | Load |
|---|---|---|---|
| `fct_daily_asset_price` | one row per **date × asset** (observed daily data only) | `egp_per_unit`, `units_per_egp`, `is_forward_filled`, `source_key` | **Incremental**, `delete+insert` on `(date_key, asset_key)` (same on DuckDB and MotherDuck). A 7-day lookback picks up late corrections |
| `fct_monthly_asset_price` | one row per **month × asset** | `egp_per_unit_avg`, `egp_per_unit_month_end`, `is_derived` (true for derived historical gold), `source_key` | Incremental by month |
| `fct_yearly_macro` | one row per **year × indicator** | `value`, joined to `dim_date` on the year-end date | Full refresh (under 1k rows) |

### Analytics marts (what the dashboard reads)

Dashboard pages stay simplest with wide, pre-joined tables, so each Evidence page reads one flat mart:

- `mart_egp_purchasing_power`: the value of 1,000 EGP held since a start date, in USD, gold and BTC terms.
- `mart_asset_returns_yearly`: the nominal yearly return of each asset in EGP, the **real return** (deflated by CPI), and the ranking per year.
- `mart_float_event_impact`: the change in each asset over windows of 30, 90 and 365 days before and after each float.
- `mart_macro_overview`: GDP, inflation, unemployment and the yearly average USD/EGP side by side.

### Business rules (encoded and tested in dbt)

1. **Source precedence**: for a fiat pair on a date, Frankfurter wins over currency-api. For gold, observed currency-api data wins over the derived series.
2. **Weekends and holidays**: FX is published on business days only. The intermediate layer forward-fills the last known rate across non-trading days and sets `is_forward_filled = true`.
3. **Rate direction**: all prices are stored as **EGP per one unit of the asset** ("1 USD = 48 EGP").
4. **Real return** = (1 + nominal return) / (1 + CPI inflation) − 1, per calendar year.

---

## 6. TDD strategy (tests first, at every layer)

The rule for every task: **write the failing test, see it fail for the right reason, write the minimum code to pass, refactor, commit.** No production code without a red test first.

| Layer | Tooling | What the tests prove (written before the code) |
|---|---|---|
| **1. Ingestion units** | pytest + **respx** (mocks httpx) + recorded JSON fixtures | The right URL and params are built. Long ranges are split into yearly chunks. 429 and 5xx are retried with backoff, and other 4xx errors fail fast. A currency-api 404 for a missing date means "no data", not a crash. Fiat codes from currency-api are filtered out. The gold client parses monthly and daily rows. |
| **2. Contracts** | pydantic + pytest; `@pytest.mark.live` for real calls | Every fixture parses into its contract, and a renamed field or changed type fails. **Live contract tests** run nightly in CI (not on every push), so we notice when an API changes shape. |
| **3. Load / warehouse** | pytest + temp DuckDB file | Raw JSON lands in the right path. **Loading the same partition twice gives the same rows (idempotency)**. Metadata columns are filled. A failed load rolls back and leaves no partial partition. The same writer code runs against MotherDuck in prod, so no second implementation needs testing. |
| **4. dbt models** | **dbt unit tests** (`unit_tests:` in YAML) for logic; data tests for outputs | *Unit*: rate inversion, the precedence rule, forward fill, gold derivation, real return, and event windows, each checked against small hand-written inputs. *Data*: `unique` and `not_null` on keys, `relationships` from facts to dims, `accepted_values` on `asset_class`, `egp_per_unit > 0`, no gap over 5 days in the daily series, derived vs observed gold within tolerance, and source freshness (fail if no new FX in 4 days). **Model contracts** are enforced on analytics marts, so dashboard columns can't change silently. |
| **5. Airflow DAGs** | pytest inside the Airflow container (`just test-dags`) | Every DAG imports with no errors (DagBag test). The expected DAG ids, tasks, dependencies, schedules, `catchup`, retries and tags are set. Each task calls the right `src/` function for its data interval (mocked). Assets wire raw loads to the dbt DAG. `dag.test()` runs a full DAG for one date against fixtures. |
| **6. End to end** | pytest, fixtures only, no network, DuckDB | One date goes through extract, land, load and `dbt build`, and the marts are non-empty and pass all tests. Runs in CI on every push. |
| **7. Prod target** | manual CI job with the `MOTHERDUCK_TOKEN` secret | `dbt build --target prod` against a separate MotherDuck CI database. Dev and prod run the same engine, so this checks credentials and the connection, not SQL portability. |
| **8. Dashboard** | dbt contracts + `exposure` + Evidence build in CI | Each Evidence page is declared as a dbt exposure that depends on its mart, so lineage shows which page breaks if a model changes. CI builds the Evidence site against the e2e DuckDB file, so a broken query or renamed column fails the build before it reaches GitHub Pages. |

**Test pyramid target**: many fast unit tests (under 5 s total), dozens of integration tests on DuckDB (under 30 s), a handful of DAG tests, and one e2e test. Coverage gate of 85% on `src/`.

**Fixtures**: recorded once from the real APIs into `tests/fixtures/`, plus hand-made edge cases (empty day, 404, malformed payload, a new field appearing).

---

## 7. Incremental loads, idempotent reruns and backfills (Airflow)

| DAG | Schedule (Africa/Cairo) | What one run does |
|---|---|---|
| `egp_fx_daily` | daily 06:00 | Fetches its data interval plus a 7-day lookback from Frankfurter and rewrites those partitions |
| `egp_metals_crypto_daily` | daily 06:00 | Fetches one date from currency-api |
| `egp_gold_history_load` | manual (one-off) | Loads the monthly World Bank gold history once. The history is frozen, so no schedule is needed |
| `egp_macro_yearly` | weekly (World Bank revises figures) | Fetches all years per indicator and rewrites the raw table |
| `egp_fx_historical_load` | manual, with `start` and `end` params | One-off history load from 1994, chunked into yearly Frankfurter calls (about 33 calls) |
| `egp_dbt_build` | **Asset-triggered** when any raw table updates | Cosmos runs dbt models and tests as separate tasks |

- **Idempotency**: every task works on its **data interval**, not on "now", and every write replaces whole partitions. Rerunning any DAG run any number of times gives the same tables. This is proven by tests (section 6, layers 3 and 5).
- **Backfill**: from the Airflow UI or `airflow backfill create --dag-id egp_metals_crypto_daily --from-date ... --to-date ...`, with `max_active_runs` capped (for example 8) to stay polite to the CDN. Frankfurter history doesn't need thousands of daily runs because its range endpoint loads years per call.
- **Late corrections**: the 7-day lookback re-fetches recent FX, and dbt's incremental lookback re-merges it.
- **Full rebuild**: `dbt build --full-refresh` rebuilds every model from `raw` without calling any API.

---

## 8. Expected capacity and volume

| Item | Estimate |
|---|---|
| Frankfurter rows | about 33 years × 260 business days × 6 quotes ≈ **50k rows** |
| currency-api rows | about 1–3k days × 4 assets ≈ **5–12k rows**; raw JSON about 15–45 MB |
| Gold USD history | **under 1k rows** monthly, plus recent daily rows |
| World Bank rows | 5–10 indicators × 65 years ≈ **under 1k rows** |
| `fct_daily_asset_price` after forward fill | about 12k days × 6 fiat plus recent metals/crypto ≈ **80–100k rows** |
| Total MotherDuck storage | **under 100 MB** (free plan is 10 GB) |
| MotherDuck compute | one daily load + `dbt build` + one dashboard build: a few compute minutes a day, inside the free 10 hours a month |
| Dashboard viewing | static files on GitHub Pages, so views cost no database compute at all |
| Daily run | under 10 API calls, about **2–4 minutes** end to end, mostly Airflow and dbt task startup |
| Full historical backfill | about 33 Frankfurter calls plus one call per currency-api date: roughly **10–20 minutes** with 8 parallel runs |
| Local machine | the Airflow stack in Docker needs about **4 GB RAM** (Docker Desktop on Windows: give WSL2 at least 4–6 GB) |

**Headroom**: data volume is tiny for MotherDuck. The real limits are the **politeness limits of the free APIs** and Airflow's per-task overhead, not storage or compute.

---

## 9. Scalability and portability ("runs anywhere")

1. **Docker first**: `docker compose up` starts the full Airflow stack with our code baked into the image. It runs the same on Windows (Docker Desktop + WSL2), macOS, Linux or a cloud VM.
2. **Native dev where possible**: `src/` and dbt-on-DuckDB run natively on Windows with `uv`, so most of the TDD loop is fast and needs no Docker.
3. **All configuration through env vars** (`pydantic-settings`, `.env.example`): warehouse connection string, MotherDuck token, raw data folder, quote currencies, concurrency, date ranges.
4. **One engine, two locations**:
   - Python: one DuckDB writer. `WAREHOUSE_PATH=data/warehouse/egp.duckdb` locally and `md:egp` in prod. Nothing else changes.
   - dbt: one `dbt-duckdb` adapter, with `dev` (local file) and `prod` (`md:egp`) targets. No cross-database macros are needed.
   - Raw storage: `data/raw/` on the machine that runs Airflow.
5. **Secrets**: `MOTHERDUCK_TOKEN` lives in `.env` (gitignored) for Airflow and in a GitHub Actions secret for the dashboard build. It is never committed. The `.gitignore`, the pre-commit gitleaks hook and the CI secret scan enforce this. The repo is public, so this matters.
6. **Cloud deployment path** (later): the same image runs on any small VM if this ever needs to run unattended. MotherDuck and GitHub Pages already run in the cloud.
7. **More sources or countries**: adding a source means one client, one contract, one staging folder and tests. The base currency is a config value, so the same pipeline can track another currency (for example NGN or TRY).

---

## 10. Implementation phases (each one is TDD)

| Phase | Deliverable | Done when |
|---|---|---|
| 0. Data probe ✅ | A short script that checks real coverage: EGP history in Frankfurter v2 (provider, gaps), the **first date currency-api has EGP and XAU**, the gold USD history's grain by period, and World Bank indicator codes | Coverage numbers written into this plan |
| 1. Skeleton ✅ | uv project, ruff/mypy/pytest, pre-commit, CI on an empty suite, justfile, Airflow Dockerfile and compose | CI is green, Airflow UI opens locally |
| 2. MotherDuck setup | `docs/setup_motherduck.md`: free Lite account with no card, an access token in `.env` and as a GitHub secret, an `egp` database with `raw`/`staging`/`marts`/`analytics` schemas | A smoke script connects with the token and lists the schemas |
| 3. Ingestion | 4 clients + contracts + fixtures, tests first | Unit and contract tests pass |
| 4. Landing and load | raw store, DuckDB writer (local file and MotherDuck), idempotency tests | Loading the same partition twice is tested and identical |
| 5. dbt | seeds, staging, intermediate, star schema, analytics marts, unit and data tests | `dbt build` green on DuckDB fixtures and against MotherDuck |
| 6. Airflow | DAGs, Assets, Cosmos task group, DAG tests | e2e test passes, a backfill runs from the UI |
| 7. History load | full backfill into MotherDuck | Row counts match section 8 estimates, all dbt tests pass in prod |
| 8. Dashboard | Evidence project (4 pages), dbt exposures, CI build, daily GitHub Pages deploy workflow | Public GitHub Pages link and screenshots in README |
| 9. Polish | README, architecture diagram, ADRs, dbt docs published to GitHub Pages | A reviewer can follow the README and run it locally |

---

## 11. Risks and open questions

1. **Gold history grain.** The fallback is monthly from 1994-01 to 2024-02. Daily gold starts on 2024-03-02 from currency-api. The dashboard labels the older part as monthly and derived.
2. **Gold source reliability.** freegoldapi.com is a community project and its feed stopped updating on 2026-02-20 (seen in phase 0). We only need its frozen World Bank monthly rows, so this doesn't block us. The client sits behind the same contract as a World Bank Pink Sheet reader, so the source can be swapped without touching dbt.
3. **Official vs parallel-market rate.** Before each float, the official rate understated the real devaluation. Free APIs only give official rates, and the dashboard will say so.
4. **Frankfurter rate limiting.** Phase 0 got HTTP 429 on 5 of 33 rapid yearly calls. The ingester must pause between calls and honor `Retry-After` with longer backoff, and a test will cover this. Confirmed in phase 1: with a 2 s pause and `Retry-After` handling, the probe got 33 of 33 calls and 0 gaps.
5. **MotherDuck free-plan limits.** The Lite plan gives 10 GB and 10 compute hours a month, and MotherDuck could change its free terms. Our use is far below the limits, and with no card on file nothing can be billed. If MotherDuck ever stops being free, the pipeline falls back to a local DuckDB file with no code changes, only a different connection string.
6. **Free APIs have no SLA.** Retries, raw landing and freshness tests limit the impact.
7. **Dashboard freshness.** The Evidence site shows data as of its last build. The daily deploy runs after the pipeline (06:00 Cairo), and every page shows its build time so viewers know how fresh the data is.

---

## 12. Future improvements

- **Alerting**: Airflow failure callbacks and dbt freshness results sent to Slack or email.
- **Data observability**: dbt test results stored in a table and shown as a "pipeline health" page in the dashboard.
- **Parallel-market EGP rate** to show the gap with the official rate before each float.
- **Managed deployment** on a small VM so Airflow runs unattended every day, and the dashboard deploy is triggered by the pipeline instead of on a schedule.
- **Live dashboard option**: if live queries are ever needed, a BI tool with a DuckDB/MotherDuck connector can sit next to the static site.
- **Lineage** with OpenLineage (Airflow has a built-in provider) and Marquez.
- **Multi-currency mode**: run the same pipeline for several emerging-market currencies and compare them.
- **Forecasting mart** (simple ARIMA/Prophet) on USD/EGP as an analytics extra.
