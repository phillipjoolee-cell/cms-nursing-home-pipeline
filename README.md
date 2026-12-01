# CMS Nursing Home Pipeline

## What it is
This pipeline takes nursing home records from the CMS public data API and runs them through ingestion, standardization, and modeling into a facility table and a citation table. The goal is to answer questions like "which facilities keep getting severe citations?"

Why nursing homes: it's real, messy public healthcare data that CMS updates monthly. Senior care often doesn't get the same attention for improvement as other areas, and tracking citation patterns can show which facilities need to improve so residents get better care.

## Data sources
- CMS Provider Info API (https://data.cms.gov/provider-data/api/1/datastore/query/4pq5-n9py/0)
- CMS Health Deficiencies API (planned)

## Grain
One row per facility (CCN) per snapshot month. Why snapshots: CMS releases new data every month. Each run loads that month as its own snapshot using an upsert on (CCN, snapshot_month), so rerunning the same month replaces only that month's rows instead of creating duplicates. Older months stay in the table, so I can compare a facility's results across months.

## Status
- Done: ingest.py pages through the Provider Info API, saves each page as raw JSON, and checks rows pulled against the API's own count (14,686 rows, match).
- Done: Python environment managed with uv (dependencies locked in uv.lock).
- Done: Postgres running in Docker (container `cms-postgres`) with a named volume, so data survives container restarts. Connected with pgcli.
- Done: load_postgres.py loads all 30 raw pages (14,686 facilities x 102 columns) into Postgres table `provider_info_raw`, with two checks: row count (DataFrame = database, 14,686 = 14,686) and duplicates (distinct CCN = total rows, 14,686 = 14,686). Reruns are safe.
- Done: added a `snapshot_month` column to complete the planned grain. Its value comes straight from the `processing_date` that ships with the CMS data (2026-10-01 for this release), converted to a real date. A new check stops the load if the file has more than one processing date or none at all. Added a primary key on (CCN, snapshot_month) in psql to confirm there are no duplicates.
- Next: `replace` drops the table on every run, which also drops the primary key. Create the table with the key once, then load with an upsert (INSERT ... ON CONFLICT) on (CCN, snapshot_month).

## load_postgres.py
Loads every raw page of CMS Provider Info data (`data/raw/page_*.json`, 30 files) into a Postgres table, `provider_info_raw`.
- Finds every page file with `glob`, turns each page's `results` into a pandas DataFrame, and combines them into one DataFrame with `pd.concat` (14,686 x 102), then adds `snapshot_month` (103 columns).
- Uses a SQLAlchemy engine so pandas can talk to Postgres.
- Writes once with `if_exists="replace"`, outside the loop. Nothing is written until every page is read, so a crash halfway leaves the table untouched, and a rerun always ends with the same rows. Writing page by page with `append` would duplicate pages on a rerun. Multiple months will need an upsert on (CCN, snapshot_month).
- Check 1, row count: counts rows in `provider_info_raw` (`SELECT COUNT(*)`) and compares them to the DataFrame. Catches rows lost between pandas and Postgres.
- Check 2, duplicates: compares distinct CCNs to total rows. The grain is one row per facility per snapshot, so any gap means a facility shows up twice.
- Check 3, one release per load: before writing, `snapshot_month` (from `processing_date`) must have exactly one value. More than one means the file mixes CMS releases; zero means the date is missing. Either way the script raises an error and nothing is written.

## Run it
```
uv sync
uv run python ingest.py
# first time: create the Postgres container (runs in the background)
docker run -d --name cms-postgres -e POSTGRES_USER=root -e POSTGRES_PASSWORD=root -e POSTGRES_DB=ny_taxi \
  -p 5433:5432 -v cms_pgdata:/var/lib/postgresql/data postgres:16
# after that: docker start cms-postgres
uv run python load_postgres.py
```
No `--rm`: that flag deletes the container when it stops, which is what left port 5433 empty once.
Port 5433 on the host because a local Postgres already uses 5432.

`zoomcamp/` holds course practice (Dockerfile + toy pipeline), separate from the CMS code.