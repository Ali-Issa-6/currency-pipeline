# EGP Value Pipeline

A daily batch ELT pipeline that tells one story: **how the Egyptian pound lost value through
the 2016 and 2024 floats, and what held value instead** (USD, gold, crypto), in nominal and
real (inflation-adjusted) terms.

Airflow 3 orchestrates Python extract-and-load steps and a dbt project on DuckDB: a local file
in development and CI, and MotherDuck (hosted DuckDB) in production. An Evidence dashboard is
built from the analytics tables and published to GitHub Pages.

> Status: **phase 2 (MotherDuck setup)**. See [docs/PLAN.md](docs/PLAN.md) for the full
> plan, data sources, star schema and phase list.

## Quickstart

Requirements: [uv](https://docs.astral.sh/uv/), [just](https://github.com/casey/just)
(`winget install Casey.Just`), and Docker Desktop for Airflow.

```bash
just setup     # Python 3.12 env + git hooks
just check     # ruff, mypy (strict), pytest with an 85% coverage gate
just env       # create .env with generated secrets
just up        # build the image and start Airflow on http://localhost:8080
just down      # stop Airflow
just md-setup  # create the MotherDuck database and schemas (see docs/setup_motherduck.md)
```

Run `just` to list every recipe.

## Layout

| Path | What it holds |
|---|---|
| `src/egp_pipeline/` | All pipeline logic, with no Airflow imports, so it is testable natively |
| `dags/` | Thin Airflow DAG wrappers that call `src/` (from phase 6) |
| `tests/` | pytest suite (`unit/` now; contract, integration, DAG and e2e layers later) |
| `docker/`, `docker-compose.yml` | Airflow 3.4 image with the package installed, LocalExecutor stack |
| `scripts/probe/` | Phase 0 data-coverage probe (stdlib only). Report in `docs/phase0/` |
| `.github/workflows/ci.yml` | Lint, types, tests, secret scan, image build on every push |

## Quality gates

Every commit runs pre-commit: ruff (lint and format), mypy strict, gitleaks secret scan and
file hygiene checks. Commits straight to `main` or `develop` are blocked; work happens on
`feature/phase-N-*` branches.
