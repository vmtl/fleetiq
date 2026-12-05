from collections import Counter
from pathlib import Path
import pandas as pd
from navigation import SECTIONS,expected_labels
from presentation import overview_metrics,read_status

LEGACY={"Failure Hotspots","Compare vehicles","Problem categories","Component deep dive",
        "Problem Intelligence","Reported incidents","Complaint records","Sales data",
        "Repair costs","Maintenance timing","Safety recalls","Ownership economics",
        "Vehicle report","Fleet workspace"}

def test_all_legacy_panels_preserved_once():
    assert len(SECTIONS)==7
    panels=[p for group in SECTIONS.values() for p in group]
    assert set(panels)==LEGACY
    assert len(panels)==len(LEGACY)
    assert all(v==1 for v in Counter(expected_labels()).values())

def test_overview_counts_distinct_ids_and_components():
    c=pd.DataFrame({"odi_number":["a","a","b"],"vehicle":["Van","Van","Truck"],"model_year":[2020,2020,2021]})
    assert overview_metrics(c)=={"reports":2,"component_rows":3,"platforms":2,"model_years":2}

def test_missing_snapshot_metadata(tmp_path):
    assert read_status(tmp_path)=={}
    (tmp_path/"refresh_status.json").write_text("invalid")
    assert read_status(tmp_path)=={}
