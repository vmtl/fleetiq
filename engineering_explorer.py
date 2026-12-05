"""Read-only engineering evidence from the actual public analytical snapshot."""
from pathlib import Path
from statistics import median
from time import perf_counter_ns
import argparse
import json
import platform
import re
import duckdb
import pandas as pd
from database.build_database import DATASETS, METADATA, fingerprint, validate
from data_access import query

CORE=("dim_vehicle","fact_complaint","bridge_complaint_component","bridge_complaint_issue","fact_sales","snapshot_manifest")
VIEWS=("complaint_summary","component_counts","annual_sales","annual_complaint_counts","fact_problem",
       "fact_maintenance","fact_maintenance_cost","fact_repair_cost","dim_component","complaint_age_observations")
ALLOWED=frozenset((*CORE,*VIEWS,*("stage_"+x for x in DATASETS)))
DEMOS={
    "Complaint grain reconciliation": {
        "description":"Compare component-grain rows with distinct ODI reports by model year and vehicle.",
        "sql":"""SELECT vehicle, model_year,
  COUNT(*) AS component_records,
  COUNT(DISTINCT odi_number) AS unique_reports
FROM stage_complaints
WHERE TRY_CAST(model_year AS INTEGER) BETWEEN ? AND ?
GROUP BY vehicle, model_year
ORDER BY vehicle, model_year""",
        "year_kind":"Model year"},
    "Component bridge join": {
        "description":"Join the complaint fact to the component bridge without treating component rows as independent vehicles.",
        "sql":"""SELECT f.vehicle, b.component,
  COUNT(DISTINCT f.odi_number) AS reports
FROM fact_complaint f
JOIN bridge_complaint_component b USING (odi_number)
WHERE f.model_year BETWEEN ? AND ?
GROUP BY f.vehicle, b.component
ORDER BY reports DESC, f.vehicle, b.component""",
        "year_kind":"Model year"},
    "Calendar-year reporting index": {
        "description":"Use complete positive annual sales windows and distinct receipt-year reports. Not a failure rate.",
        "sql":"""WITH eligible AS (
  SELECT vehicle, SUM(us_sales) AS sales_units
  FROM annual_sales
  WHERE calendar_year BETWEEN ? AND ?
  GROUP BY vehicle HAVING COUNT(*) = ?
), reports AS (
  SELECT vehicle, SUM(complaints) AS reports
  FROM annual_complaint_counts
  WHERE report_year BETWEEN ? AND ?
  GROUP BY vehicle
)
SELECT e.vehicle, e.sales_units,
  COALESCE(r.reports,0) AS reports,
  1000.0 * COALESCE(r.reports,0) / e.sales_units AS reporting_index
FROM eligible e LEFT JOIN reports r USING(vehicle)
ORDER BY e.vehicle""",
        "year_kind":"Calendar year"},
    "Window function: component rankings": {
        "description":"Dense-rank reported components within each vehicle using distinct complaint IDs; ties retain the same rank.",
        "sql":"""WITH counts AS (
  SELECT f.vehicle, b.component,
    COUNT(DISTINCT f.odi_number) AS reports
  FROM fact_complaint f
  JOIN bridge_complaint_component b USING (odi_number)
  WHERE f.model_year BETWEEN ? AND ?
  GROUP BY f.vehicle, b.component
)
SELECT vehicle, component, reports,
  DENSE_RANK() OVER (PARTITION BY vehicle ORDER BY reports DESC) AS component_rank
FROM counts
ORDER BY vehicle, component_rank, component""",
        "year_kind":"Model year"},
    "Approximate-age cohorts": {
        "description":"Count reports through age three for completed calendar-year observation windows only; no exposure denominator.",
        "sql":"""SELECT vehicle, approx_age,
  COUNT(DISTINCT odi_number) AS reports,
  COUNT(DISTINCT model_year) AS reporting_model_years
FROM complaint_age_observations
WHERE model_year BETWEEN ? AND ?
  AND approx_age BETWEEN 0 AND 3
  AND model_year + 3 < ?
  AND receipt_year < ?
GROUP BY vehicle, approx_age
ORDER BY vehicle, approx_age""",
        "year_kind":"Model year"},
}

def catalog(database):
    tables=query(database,"""SELECT table_name, table_type FROM information_schema.tables
        WHERE table_schema='main' AND table_catalog=current_database() ORDER BY table_name""")
    return tables[tables.table_name.isin(ALLOWED)].reset_index(drop=True)

def schema_details(database, name):
    if name not in ALLOWED:
        raise ValueError("Unknown analytical object")
    cols=query(database,"""SELECT column_name,data_type,is_nullable,ordinal_position
        FROM information_schema.columns WHERE table_schema='main'
        AND table_catalog=current_database() AND table_name=? ORDER BY ordinal_position""",(name,))
    if cols.empty:
        raise ValueError("Object is absent from snapshot")
    keys=query(database,"""SELECT constraint_type,constraint_text, constraint_column_names
        FROM duckdb_constraints() WHERE schema_name='main' AND database_name=current_database()
        AND table_name=? ORDER BY constraint_index""",(name,))
    # Name is a fixed allowlisted identifier, not a visitor-supplied SQL expression.
    rows=int(query(database,f'SELECT count(*) AS n FROM "{name}"').iloc[0,0])
    return cols,keys,rows

def relationships(database):
    return query(database,"""SELECT table_name AS child, referenced_table AS parent,
       constraint_column_names AS child_columns, referenced_column_names AS parent_columns
       FROM duckdb_constraints() WHERE schema_name='main' AND database_name=current_database()
       AND constraint_type='FOREIGN KEY' ORDER BY child,parent""")

def manifest(database,directory):
    expected=fingerprint(directory)
    actual=query(database,"SELECT filename,sha256 FROM snapshot_manifest ORDER BY filename")
    if actual.filename.duplicated().any() or set(actual.filename)!=set(expected):
        raise ValueError("Snapshot manifest does not cover the authoritative source files")
    actual["matches_current_source"]=[expected[n]==h for n,h in zip(actual.filename,actual.sha256)]
    return actual

def execute_demo(database,name,start,end,cutoff=None):
    if name not in DEMOS:
        raise ValueError("Choose a curated SQL example")
    if type(start) is not int or type(end) is not int or not 2014<=start<=end<=2100:
        raise ValueError("Invalid year window")
    if name=="Calendar-year reporting index":
        params=(start,end,end-start+1,start,end)
    elif name=="Approximate-age cohorts":
        if type(cutoff) is not int or end+3>=cutoff:
            raise ValueError("Choose a fully observed age-three cohort")
        params=(start,end,cutoff,cutoff)
    else:
        params=(start,end)
    sql=DEMOS[name]["sql"]
    return sql,params,query(database,sql,params)

def quality_checks(database,directory):
    with duckdb.connect(str(database),read_only=True) as con:
        results=validate(con,Path(directory))
    m=manifest(database,directory)
    if not m.matches_current_source.all():
        raise ValueError("Snapshot manifest differs from current source")
    rows=[{"Check":k,"Observed":v,"Status":"Passed"} for k,v in results.items()]
    rows.append({"Check":"manifest_file_hashes","Observed":len(m),"Status":"Passed"})
    return pd.DataFrame(rows)

def _pandas_summary(c):
    return c.groupby(["vehicle","vehicle_class","model_year"],as_index=False).agg(
        complaint_count=("odi_number","nunique"),component_records=("odi_number","size")
    ).sort_values(["vehicle","vehicle_class","model_year"]).reset_index(drop=True)

BENCHMARK_SQL="SELECT * FROM complaint_summary ORDER BY vehicle,vehicle_class,model_year"

def benchmark(database,directory,repetitions=5):
    """Warm connection / preloaded frame. Time aggregation, sorting, result materialization.
    Report setup independently; no network, DB build or Streamlit rendering in timed samples.
    """
    if type(repetitions) is not int or not 3<=repetitions<=10:
        raise ValueError("Choose 3–10 benchmark repetitions")
    t=perf_counter_ns()
    frame=pd.read_csv(Path(directory)/"complaints.csv",dtype={"odi_number":"string"})
    csv_load=(perf_counter_ns()-t)/1e6
    t=perf_counter_ns()
    con=duckdb.connect(str(database),read_only=True)
    connect=(perf_counter_ns()-t)/1e6
    try:
        expected=_pandas_summary(frame)
        actual=con.execute(BENCHMARK_SQL).fetchdf()
        pd.testing.assert_frame_equal(actual,expected,check_dtype=False)
        sql_ms=[]; pandas_ms=[]
        # Alternate execution order to avoid always giving one engine the first slot.
        for i in range(repetitions):
            for engine in (("sql","pandas") if i%2==0 else ("pandas","sql")):
                t=perf_counter_ns()
                result=con.execute(BENCHMARK_SQL).fetchdf() if engine=="sql" else _pandas_summary(frame)
                elapsed=(perf_counter_ns()-t)/1e6
                (sql_ms if engine=="sql" else pandas_ms).append(elapsed)
                pd.testing.assert_frame_equal(result,expected,check_dtype=False)
    finally:
        con.close()
    return {"source_rows":len(frame),"result_rows":len(expected),"repetitions":repetitions,
      "parity":"Passed","sql_ms":sql_ms,"pandas_ms":pandas_ms,
      "sql_median_ms":median(sql_ms),"pandas_median_ms":median(pandas_ms),
      "csv_load_ms":csv_load,"duckdb_connect_ms":connect,
      "duckdb_version":duckdb.__version__,"pandas_version":pd.__version__,
      "python_version":platform.python_version(),"platform":platform.platform(),
      "scope":"Warm connection/preloaded CSV; one warm-up each; includes sorting and dataframe materialization; no DB build, network or UI time."}

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--database",type=Path,required=True)
    parser.add_argument("--data",type=Path,default=Path(__file__).resolve().parent/"data")
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    result=benchmark(args.database,args.data)
    result["manifest"]=manifest(args.database,args.data).to_dict("records")
    args.output.write_text(json.dumps(result,indent=2),encoding="utf-8")
    print(json.dumps({k:v for k,v in result.items() if k!="manifest"},indent=2))
