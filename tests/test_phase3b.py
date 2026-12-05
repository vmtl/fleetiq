from pathlib import Path
import pandas as pd
from evaluate_narratives import evaluate
from maintenance_intelligence import validate_schedule
DATA=Path(__file__).resolve().parents[1]/"data"

def test_2025_scope():
    m=validate_schedule(pd.read_csv(DATA/"maintenance_schedules.csv"))
    rows=m[(m.vehicle=="Ford Transit") & (m.model_year_start==2025)]
    assert len(rows)==8
    oils=rows[rows.task.str.contains("Engine oil")]
    assert set(oils.interval_miles)=={10000,15000}
    assert oils.schedule_mode.eq("advisory").all()

def test_candidate_review_covers_pinned_inventory():
    keys=["make","model","model_year"]
    a=pd.read_csv(DATA/"classification_review.csv")
    assert not a.duplicated(keys).any()
    assert set(a.decision)<={"hold","exclude_recommended","inclusion_candidate"}
    assert a.loc[a.model.eq("3500") & a.make.eq("RAM"),"decision"].eq("hold").all()
    # Review is a pinned snapshot, not a dynamic assertion about future refreshes.

def test_evaluation_seed():
    a=evaluate(DATA)
    assert a["sample_size"]==10
    assert sum(a[k] for k in ("tp","fp","tn","fn"))==10
    assert 0<=a["recall"]<=1

def test_primary_sales_provenance():
    s=pd.read_csv(DATA/"sales_selection.csv")
    x=s[s.vehicle.eq("Ford Transit") & s.calendar_year.isin([2023,2024,2025])]
    assert dict(zip(x.calendar_year,x.us_sales))=={2023:129009,2024:152738,2025:161797}
    assert x.source_name.eq("Ford Motor Company").all()
