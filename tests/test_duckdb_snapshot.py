from pathlib import Path
import pandas as pd
import pytest
from database.build_database import build
from data_access import complaint_summary, reporting_index, query

ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/"data"

@pytest.fixture(scope="module")
def snapshot(tmp_path_factory):
    path=tmp_path_factory.mktemp("duckdb")/"snapshot.duckdb"
    build(DATA,path)
    return path

def test_summary_parity(snapshot):
    expected=pd.read_csv(DATA/"summary.csv").sort_values(["vehicle","vehicle_class","model_year"]).reset_index(drop=True)
    pd.testing.assert_frame_equal(complaint_summary(snapshot),expected,check_dtype=False)

@pytest.mark.parametrize("start,end",[(2015,2025),(2018,2023),(2020,2020),(2024,2025),(2026,2026)])
def test_reporting_parity(snapshot,start,end):
    sales=pd.read_csv(DATA/"sales_selection.csv")
    sales=sales.loc[sales.calendar_year.between(start,end)&sales.selection_status.eq("selected")&
                    sales.comparison_eligibility.eq("annual_sales_only")&sales.us_sales.gt(0)]
    totals=sales.groupby("vehicle").us_sales.agg(["sum","size"])
    totals=totals[totals["size"]==end-start+1]
    c=pd.read_csv(DATA/"complaints.csv",dtype={"odi_number":"string"})
    years=pd.to_datetime(c.date_received.astype("string"),format="%Y%m%d",errors="coerce").dt.year
    reports=c.loc[years.between(start,end)].groupby("vehicle").odi_number.nunique()
    expected=totals["sum"].rename("sales_units").to_frame()
    expected["reports"]=reports.reindex(expected.index,fill_value=0)
    expected["reporting_index"]=1000*expected.reports/expected.sales_units
    pd.testing.assert_frame_equal(reporting_index(snapshot,start,end),expected.reset_index(),check_dtype=False,check_index_type=False)

def test_component_parity(snapshot):
    c=pd.read_csv(DATA/"complaints.csv",dtype={"odi_number":"string"})
    c["component"]=c.component.fillna("UNKNOWN OR OTHER")
    expected=c.groupby(["vehicle","model_year","component"]).odi_number.nunique().rename("complaints").reset_index()
    actual=query(snapshot,"SELECT * FROM component_counts ORDER BY vehicle,model_year,component")
    pd.testing.assert_frame_equal(actual,expected,check_dtype=False)

def test_read_only(snapshot):
    with pytest.raises(Exception):
        query(snapshot,"DROP TABLE fact_sales")
