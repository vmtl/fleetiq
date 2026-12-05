from pathlib import Path
import pandas as pd
import pytest
from database.build_database import build
from engineering_explorer import catalog,schema_details,relationships,manifest,execute_demo,quality_checks,benchmark,DEMOS
from data_access import reporting_index
from snapshot_access import analytical_database

DATA=Path(__file__).resolve().parents[1]/"data"
@pytest.fixture(scope="module")
def db(tmp_path_factory):
    p=tmp_path_factory.mktemp("eng")/"snapshot.duckdb"
    build(DATA,p)
    return p

def test_actual_catalog_and_constraints(db):
    c=catalog(db)
    assert len(c[c.table_type.eq("BASE TABLE")])==19
    assert len(c[c.table_type.eq("VIEW")])==10
    cols,keys,n=schema_details(db,"fact_complaint")
    assert "odi_number" in cols.column_name.tolist()
    assert "PRIMARY KEY" in keys.constraint_type.tolist()
    assert n==pd.read_csv(DATA/"complaints.csv").odi_number.nunique()
    edges=relationships(db)
    assert set(zip(edges.child,edges.parent))=={
        ("fact_complaint","dim_vehicle"),("fact_sales","dim_vehicle"),
        ("bridge_complaint_component","fact_complaint"),("bridge_complaint_issue","fact_complaint")}
    with pytest.raises(ValueError): schema_details(db,'fact_complaint; DROP TABLE fact_sales')

def test_manifest_and_live_validation(db):
    m=manifest(db,DATA)
    assert len(m)==16 and m.matches_current_source.all()
    assert quality_checks(db,DATA).Status.eq("Passed").all()

@pytest.mark.parametrize("name",list(DEMOS))
def test_curated_sql_executes(db,name):
    sql,params,r=execute_demo(db,name,2018,2021,2026)
    assert not r.empty
    assert len(params)>=2
    if name=="Calendar-year reporting index":
        pd.testing.assert_frame_equal(r,reporting_index(db,2018,2021),check_dtype=False)
    if name=="Window function: component rankings":
        assert r.groupby("vehicle").component_rank.min().eq(1).all()

def test_query_rejects_unknown_and_incomplete(db):
    with pytest.raises(ValueError): execute_demo(db,"SELECT * FROM read_csv('/etc/passwd')",2018,2021)
    with pytest.raises(ValueError): execute_demo(db,"Approximate-age cohorts",2020,2025,2026)
    with pytest.raises(ValueError): execute_demo(db,"Component bridge join",2025,2020)

def test_measured_benchmark(db):
    r=benchmark(db,DATA,3)
    assert r["parity"]=="Passed" and r["repetitions"]==3
    assert len(r["sql_ms"])==len(r["pandas_ms"])==3
    assert min(r["sql_ms"]+r["pandas_ms"])>=0
    assert r["source_rows"]==len(pd.read_csv(DATA/"complaints.csv"))
    assert r["result_rows"]==len(pd.read_csv(DATA/"summary.csv"))
    with pytest.raises(ValueError): benchmark(db,DATA,100)

def test_csv_mode_no_sql(monkeypatch):
    monkeypatch.setenv("FLEETIQ_BACKEND","csv")
    assert analytical_database(DATA) is None
