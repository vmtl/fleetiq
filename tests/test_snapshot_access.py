from pathlib import Path
import pandas as pd
import pytest
from snapshot_access import read_reference, sales_totals, snapshot_version, backend_status
DATA=Path(__file__).resolve().parents[1]/"data"

@pytest.mark.parametrize("name",["complaints","summary","problem_analysis","problem_summary","sales_clean","sales_selection","maintenance_schedules","maintenance_cost_refs","repair_costs"])
def test_reference_parity(monkeypatch,name):
    monkeypatch.setenv("FLEETIQ_BACKEND","strict")
    p=DATA/(name+".csv")
    actual=read_reference(p)
    expected=pd.read_csv(p)
    pd.testing.assert_frame_equal(actual,expected)

def test_backends(monkeypatch):
    monkeypatch.setenv("FLEETIQ_BACKEND","strict")
    assert backend_status(DATA)=="DuckDB"
    a=sales_totals(DATA,2018,2023)
    monkeypatch.setenv("FLEETIQ_BACKEND","csv")
    assert backend_status(DATA)=="CSV fallback"
    b=sales_totals(DATA,2018,2023)
    pd.testing.assert_series_equal(a,b,check_dtype=False)

def test_fingerprint_changes(tmp_path):
    p=tmp_path/"summary.csv"
    p.write_text("a\n1\n")
    a=snapshot_version(tmp_path)
    p.write_text("a\n2\n")
    assert snapshot_version(tmp_path)!=a
