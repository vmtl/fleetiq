from pathlib import Path
import shutil
import pandas as pd
import pytest
from quality_coverage import audit
DATA=Path(__file__).resolve().parents[1]/"data"

def test_coverage_reconciles():
    a=audit(DATA)
    assert a["sales"]["rows"]==624
    assert a["sales"]["manufacturer_verified"]==28
    assert a["repair"]["reference_rows"]>=16
    assert a["maintenance"]["certified_complete_configurations"]==0
    assert sum(a["classification"]["complaint_classification_counts"].values())==len(pd.read_csv(DATA/"problem_analysis.csv"))

def test_duplicate_sales_rejected(tmp_path):
    shutil.copytree(DATA,tmp_path/"data")
    p=tmp_path/"data"/"sales_selection.csv"
    s=pd.read_csv(p)
    pd.concat([s,s.iloc[:1]]).to_csv(p,index=False)
    with pytest.raises(ValueError,match="Duplicate sales key"):
        audit(p.parent)
