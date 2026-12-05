# FleetIQ — engineering case study

## Business problem
Commercial vehicle researchers and small fleet operators need a consistent way to compare self-reported problems, manufacturer maintenance guidance, source-qualified annual sales and hypothetical ownership costs. These sources use different grains and cannot safely be joined as a single failure-rate dataset.

## Engineering design
Python ingestion scans the NHTSA public complaint archive, standardizes make/model families, records unresolved classifications and creates complaint-component rows. Narrative enrichment deduplicates ODI identifiers and applies explicit symptom and repair-evidence rules, retaining unknown mileage. CSV and JSON remain authoritative. An embedded DuckDB snapshot uses a vehicle dimension, complaint and annual sales facts, complaint-to-component and complaint-to-issue bridges, staged references and a SHA-256 source manifest. Model-year and calendar-year metrics remain separate. SQL-to-pandas parity tests protect prior analytical behavior.

## Reliability and controls
The builder creates a candidate database, validates keys, counts, source metadata and summary parity, checks input fingerprints, then atomically replaces the derived snapshot. Streamlit uses versioned access with a CSV fallback. Branch CI runs a pinned original baseline, full candidate regression, fresh ingestion and snapshot validation before development-only publication. User fleet uploads are session-local, not public analytical inputs. SQL demonstrations are curated with bound parameters and read-only database connections.

## Evidence (historical, December 5, 2026)
Verified GitHub Actions run [47530709770](https://github.com/vmtl/fleetiq/actions/runs/47530709770) tested commit `2c239d7`. The original baseline passed 58 tests; candidate and fresh-ingestion jobs each passed 112 tests, and development publication succeeded at `2ebb05a3`. Fresh ingestion scanned 2,272,548 source rows, retained 5,474 component-grain rows and 3,818 distinct complaint IDs across 47 platforms. 54 model-year review candidates remained. These are snapshot measurements, not claims about current live production or individual vehicle reliability.

## Analytical value
Vehicle research, age-matched cohorts, sales-window reporting indices, scoped maintenance budgeting, repair-cost scenarios, procurement constraints and fleet unit economics support transparent business decisions. Query benchmarks measure a specific equivalent aggregation with checked result parity; speed depends on environment and workload.

## Limitations and future work
Complaints are self-reported, not verified repair events or vehicle-population exposure. Sales coverage is incomplete and manufacturer verification applies to only a subset. OEM reference coverage is not complete. The narrative evaluation is a small development sample, not independent holdout performance. Cost models are deterministic scenarios, not predictions. No production deployment, personal-data persistence or remote database is required for this portfolio release branch.

## Reproduce locally
Use Python 3.12, install `requirements-v2.txt`, then run:
```bash
python -m database.build_database --output /tmp/fleetiq.duckdb
python -m pytest -q
python engineering_explorer.py --database /tmp/fleetiq.duckdb --output /tmp/fleetiq-benchmark.json
streamlit run app.py
```
