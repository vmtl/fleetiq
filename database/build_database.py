"""Build a disposable, reproducible analytical snapshot from committed CSVs."""
from pathlib import Path
import argparse
import hashlib
import json
import os
import tempfile
import duckdb

ROOT = Path(__file__).resolve().parents[1]
DATASETS = (
    "complaints", "summary", "problem_analysis", "problem_summary",
    "sales", "sales_clean", "sales_selection", "sales_verification",
    "maintenance_schedules", "maintenance_cost_refs", "repair_costs",
    "model_inventory", "unmatched_models",
)
METADATA = ("refresh_status.json", "data_quality.json", "sales_quality_report.json")

def fingerprint(data_dir):
    return {name: hashlib.sha256((Path(data_dir)/name).read_bytes()).hexdigest()
            for name in [*(x+".csv" for x in DATASETS), *METADATA]}

def require(condition, message):
    if not condition:
        raise ValueError(message)

def validate(con, data_dir):
    status = json.loads((data_dir/"refresh_status.json").read_text())
    quality = json.loads((data_dir/"data_quality.json").read_text())
    sales = json.loads((data_dir/"sales_quality_report.json").read_text())
    checks = {
        "matched_rows": ("SELECT count(*) FROM stage_complaints", status["matched_rows"]),
        "unique_complaints": ("SELECT count(*) FROM fact_complaint", status["unique_complaints"]),
        "vehicle_platforms": ("SELECT count(DISTINCT vehicle) FROM fact_complaint", status["vehicle_platforms"]),
        "missing_odi": ("SELECT count(*) FROM stage_complaints WHERE odi_number IS NULL", quality["missing_odi_numbers"]),
        "missing_description": ("SELECT count(*) FROM stage_complaints WHERE description IS NULL", quality["missing_descriptions"]),
        "missing_mileage": ("SELECT count(*) FROM stage_complaints WHERE mileage IS NULL", quality["missing_mileage"]),
        "sales_rows": ("SELECT count(*) FROM fact_sales", sales["total_rows"]),
        "verified_sales": ("SELECT count(*) FROM stage_sales_clean WHERE lower(source_verified)='true'", sales["source_verified_sales_rows"]),
        "problem_rows": ("SELECT count(*) FROM stage_problem_analysis", status["unique_complaints"]),
        "problem_unique": ("SELECT count(DISTINCT odi_number) FROM stage_problem_analysis", status["unique_complaints"]),
        "orphan_problems": ("SELECT count(*) FROM stage_problem_analysis p ANTI JOIN fact_complaint f USING(odi_number)", 0),
        "missing_problems": ("SELECT count(*) FROM fact_complaint f ANTI JOIN stage_problem_analysis p USING(odi_number)", 0),
        "conflicting_identity": ("SELECT count(*) FROM (SELECT odi_number FROM stage_complaints GROUP BY odi_number HAVING count(DISTINCT vehicle)<>1 OR count(DISTINCT model_year)<>1 OR count(DISTINCT vehicle_class)<>1)", 0),
        "summary_differences": ("""SELECT count(*) FROM (
          (SELECT vehicle,vehicle_class,model_year,complaint_count,component_records FROM complaint_summary
           EXCEPT ALL SELECT vehicle,vehicle_class,cast(model_year AS INTEGER),cast(complaint_count AS BIGINT),cast(component_records AS BIGINT) FROM stage_summary)
          UNION ALL
          (SELECT vehicle,vehicle_class,cast(model_year AS INTEGER),cast(complaint_count AS BIGINT),cast(component_records AS BIGINT) FROM stage_summary
           EXCEPT ALL SELECT vehicle,vehicle_class,model_year,complaint_count,component_records FROM complaint_summary))""", 0),
    }
    # Summary view uses explicit casts; source staging preserves original text.
    results = {}
    for name,(sql,expected) in checks.items():
        actual = con.execute(sql).fetchone()[0]
        require(actual == expected, f"{name}: expected {expected}, got {actual}")
        results[name] = actual
    return results

def build(data_dir, output):
    data_dir, output = Path(data_dir).resolve(), Path(output).resolve()
    require(output.suffix == ".duckdb", "Output must be a .duckdb file")
    output.parent.mkdir(parents=True, exist_ok=True)
    manifest = fingerprint(data_dir)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        candidate = Path(tmp)/"snapshot.duckdb"
        with duckdb.connect(str(candidate)) as con:
            for name in DATASETS:
                con.execute(f"CREATE TABLE stage_{name} AS SELECT * FROM read_csv(?, all_varchar=true, header=true, sample_size=-1)", [str(data_dir/(name+".csv"))])
            con.execute((ROOT/"database/analytical_schema.sql").read_text())
            con.execute("""INSERT INTO dim_vehicle SELECT DISTINCT vehicle FROM (
              SELECT vehicle FROM stage_complaints UNION ALL SELECT vehicle FROM stage_sales_selection
              UNION ALL SELECT vehicle FROM stage_maintenance_schedules UNION ALL SELECT vehicle FROM stage_repair_costs
            ) WHERE vehicle IS NOT NULL""")
            # Problem analysis is the existing authoritative complaint-grain enrichment.
            con.execute("""INSERT INTO fact_complaint
              SELECT odi_number,vehicle,vehicle_class,cast(model_year AS INTEGER),
              try_cast(date_received AS DATE),cast(mileage_best_available AS DOUBLE),description
              FROM stage_problem_analysis""")
            con.execute("""INSERT INTO bridge_complaint_component
              SELECT DISTINCT odi_number,coalesce(component,'UNKNOWN OR OTHER') FROM stage_complaints""")
            con.execute("""INSERT INTO bridge_complaint_issue
              SELECT DISTINCT odi_number,unnest(string_split(reported_issues,' | ')) FROM stage_problem_analysis
              WHERE reported_issues IS NOT NULL""")
            con.execute("""INSERT INTO fact_sales SELECT vehicle,cast(calendar_year AS INTEGER),
              cast(us_sales AS DOUBLE),selection_status,comparison_eligibility,source_name,source_url,selection_note
              FROM stage_sales_selection""")
            con.executemany("INSERT INTO snapshot_manifest VALUES (?,?)", list(manifest.items()))
            con.execute((ROOT/"database/analytical_views.sql").read_text())
            # Source row-grain summary must not count bridge rows or enriched records.
            con.execute("""CREATE OR REPLACE VIEW complaint_summary AS SELECT vehicle,vehicle_class,
              cast(model_year AS INTEGER) AS model_year,count(DISTINCT odi_number) AS complaint_count,
              count(*) AS component_records FROM stage_complaints GROUP BY ALL""")
            results = validate(con,data_dir)
            require(manifest == fingerprint(data_dir), "Input files changed during build")
            con.execute("CHECKPOINT")
        os.replace(candidate,output)
    return results

if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--data",type=Path,default=ROOT/"data")
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    print(json.dumps(build(args.data,args.output),indent=2))
