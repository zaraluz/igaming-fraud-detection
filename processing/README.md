# processing/

dbt (dbt-duckdb) project for Phase 2: turns the raw Parquet tables
produced by `data_generation/run_pipeline.py` into the player-level
feature mart consumed by the detection layer.

> **Run dbt commands with `--profiles-dir .`** (from inside
> `processing/`) **or** `export DBT_PROFILES_DIR=processing` (from the
> repo root) -- `profiles.yml` lives here instead of `~/.dbt/`, so the
> project is portable straight out of the repo, with no per-machine
> setup step.
>
> Note: `warehouse.duckdb`'s path in `profiles.yml` is relative to
> wherever dbt is actually *invoked* from, not to `profiles.yml`
> itself -- run dbt from inside `processing/` (or pass
> `--project-dir processing` too) if you want the DB file to land
> here rather than at the repo root.

## Layout

- `models/sources.yml` -- the 6 raw tables, read straight from
  `../data/*.parquet` via the dbt-duckdb adapter's `external_location`
  (no seeds, no separate load step).
- `models/staging/` -- one 1:1 view per source table.
- `models/marts/` -- 6 player-level feature groups plus
  `player_features`, the final joined mart.
- `tests/` -- singular tests that check the injected fraud patterns
  (Phase 1) actually produced the expected signal in the feature mart.

## Prerequisites

Run pipeline first so `../data/*.parquet` exists:

```
python ../data_generation/run_pipeline.py
```
