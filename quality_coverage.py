"""Reproducible coverage audit, not independent source certification."""
from pathlib import Path
import argparse
import json
import pandas as pd

def audit(data_dir):
    p=Path(data_dir)
    read=lambda n: pd.read_csv(p/(n+".csv"))
    sales=read("sales_selection")
    clean=read("sales_clean")
    key=["vehicle","calendar_year"]
    if sales.duplicated(key).any() or clean.duplicated(key).any():
        raise ValueError("Duplicate sales key")
    joined=sales.merge(clean[key+["source_verified"]],on=key,how="outer",indicator=True,validate="one_to_one")
    if not joined["_merge"].eq("both").all():
        raise ValueError("Sales ledgers disagree on key coverage")
    eligible=sales.selection_status.eq("selected")&sales.comparison_eligibility.eq("annual_sales_only")
    if (eligible & ~pd.to_numeric(sales.us_sales,errors="coerce").gt(0)).any():
        raise ValueError("Selected annual sale is missing or nonpositive")
    maintenance=read("maintenance_schedules")
    repairs=read("repair_costs")
    candidates=read("unmatched_models")
    problems=read("problem_analysis")
    if problems.odi_number.duplicated().any():
        raise ValueError("Duplicate complaint enrichment key")
    verified=joined.source_verified.astype(str).str.lower().eq("true")
    selected=joined.selection_status.eq("selected")&joined.comparison_eligibility.eq("annual_sales_only")
    # Coverage is task presence only, never full OEM certification.
    cells={(r.vehicle,y) for r in maintenance.itertuples() if r.schedule_mode!="advisory"
           for y in range(int(r.model_year_start),int(r.model_year_end)+1)}
    return {
      "sales":{"rows":len(sales),"selected_annual":int(selected.sum()),
               "manufacturer_verified":int(verified.sum()),
               "selected_not_manufacturer_verified":int((selected&~verified).sum())},
      "maintenance":{"reference_rows":len(maintenance),"nonadvisory_vehicle_year_cells":len(cells),
                     "certified_complete_configurations":0},
      "repair":{"reference_rows":len(repairs),"by_vehicle":repairs.groupby("vehicle").size().to_dict()},
      "classification":{"unmatched_candidate_rows":len(candidates),
        "candidate_source_rows":int(candidates.complaint_rows.sum()),
        "complaint_classification_counts":problems.classification_status.value_counts(dropna=False).to_dict()},
      "limitations":["Candidate source rows are not unique complaints.",
        "Source links and selected sales do not prove independent verification.",
        "Maintenance coverage does not certify a complete configuration.",
        "Repair estimates are not actual paid costs."]
    }

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--data",type=Path,default=Path(__file__).resolve().parent/"data")
    args=parser.parse_args()
    print(json.dumps(audit(args.data),indent=2))
