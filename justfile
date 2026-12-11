# Task runner. Install: winget install Casey.Just   |   List recipes: just
set windows-shell := ["powershell.exe", "-NoLogo", "-NoProfile", "-Command"]

# List available recipes
default:
    @just --list

# Install the Python env and the git hooks
setup:
    uv sync
    uv run pre-commit install

# Create .env from .env.example with freshly generated secrets (keeps an existing .env)
env:
    uv run python -m egp_pipeline.tools.env_file

# Create the MotherDuck database and schemas, then list them (needs MOTHERDUCK_TOKEN in .env)
md-setup:
    uv run --env-file .env python -m egp_pipeline.tools.warehouse_setup

# Lint, format check and strict type check
lint:
    uv run ruff check .
    uv run ruff format --check .
    uv run mypy

# Auto-fix lint and formatting
fmt:
    uv run ruff check --fix .
    uv run ruff format .

# Run the test suite with the coverage gate
test *args:
    uv run pytest --cov {{args}}

# Run only the tests that call the real APIs and MotherDuck (network needed; .env loaded if present)
test-live:
    uv run {{ if path_exists(".env") == "true" { "--env-file .env" } else { "" } }} pytest -m live

# Everything CI runs on Python
check: lint test

# Run all pre-commit hooks on every file
hooks:
    uv run pre-commit run --all-files

# Build the Airflow image
build:
    docker compose build

# Start Airflow (UI on http://localhost:8080). Creates .env first if missing.
up: env build
    docker compose up -d

# Stop Airflow (keeps the metadata DB volume)
down:
    docker compose down

# Follow logs of all Airflow services
logs:
    docker compose logs -f
