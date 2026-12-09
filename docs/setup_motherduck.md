# MotherDuck setup

MotherDuck is hosted DuckDB and serves as this project's production warehouse. Local
development and CI use a plain DuckDB file, so you only need this to load real data or build
the public dashboard.

The free **Lite** plan is enough: 10 GB of storage and 10 compute hours a month. Our data is
under 100 MB.

## 1. Create the account (free, no card)

1. Sign up at <https://app.motherduck.com> (Google or GitHub login works).
2. Stay on the free plan and **do not add a credit card**. With no card on file, MotherDuck
   cannot bill overages, so the cost stays at $0.

## 2. Create an access token

1. In MotherDuck, open **Settings → Access Tokens → Create token**.
2. Name it after this project (for example `egp-pipeline`), with read/write access.
3. Copy the token. MotherDuck shows it only once.

## 3. Put the token where the pipeline reads it

**Locally:** add it to `.env` in the project root (created by `just env`, gitignored):

```
MOTHERDUCK_TOKEN=<your token>
```

**GitHub Actions** (used by the dashboard build): store it as a repository secret. Run this
in a terminal and paste the token when asked, so it never appears in your shell history:

```
gh secret set MOTHERDUCK_TOKEN
```

Never commit the token. The repo is public; gitleaks runs in pre-commit and CI to catch
mistakes.

## 4. Create the database and schemas

```
just md-setup
```

This creates the `egp` database with one schema per pipeline layer and lists them:

```
MotherDuck database 'egp' schemas: analytics, main, marts, raw, staging
```

| Schema | Holds |
|---|---|
| `raw` | flattened API responses, loaded by Python |
| `staging` | dbt: one cleaned model per raw table |
| `marts` | dbt: the star schema (dims and facts) |
| `analytics` | dbt: wide tables the Evidence dashboard reads |

The command is safe to rerun. Every statement uses `IF NOT EXISTS`. If the token is missing,
it stops with a message that points back here.

## Rotating the token

Create a new token, update `.env` and the GitHub secret, then delete the old token in
MotherDuck. Rerun `just md-setup` to confirm the new one works.
