# Phase 2: parallel analytical snapshot
Baseline: 21276ee44433c995175c3798b06c0235b0bc1c05.
No Neon, no production changes. Existing CSV app remains unchanged.
Install: python -m pip install -r requirements-v2.txt
Build: python -m database.build_database --output /tmp/fleetiq.duckdb
Test: python -m pytest -q
The database is derived from version-controlled data, with SHA256 input lineage.
Staging preserves CSV text; typed complaint, component, issue and sales tables
support distinct-ODI queries. Calendar-year sales indices are not failure rates.
Maintenance and repair views retain original reference scope and provenance.
The public analytical database must not contain private fleet workspace uploads.
Migration of live UI queries and scheduled refresh integration is deferred until
branch CI passes and parity is established. Do not commit generated binaries.
Local baseline execution was blocked by unavailable network and dependencies;
branch CI executes the pinned original suite before candidate validation.
