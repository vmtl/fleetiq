from pathlib import Path
import io,zipfile
import pandas as pd
import pytest
import snapshot_access as snap
from fleet_workspace import clean_assets,clean_services,import_workspace,export_workspace,empty_services
from recall_intelligence import parse_recall_response
from ownership_intelligence import annual_ownership_cost
from advanced_analytics import fleet_expansion

def assets():
    return pd.DataFrame([dict(asset_id="0007",vehicle="Ford Transit",model_year=2020,odometer=100000,status="Active")])

def services():
    return pd.DataFrame([dict(asset_id="0007",service_date="2026-01-01",service_miles=90000,operation="Oil",cost_usd=200,downtime_days=1)])

@pytest.mark.parametrize("field",["cost_usd","downtime_days","service_miles"])
def test_nonfinite_service_rejected(field):
    s=services()
    s[field]=float("inf")
    with pytest.raises(ValueError,match="finite"):
        clean_services(s,clean_assets(assets()))

def test_nonfinite_and_out_of_range_odometer():
    for mileage in (float("inf"),1000001):
        with pytest.raises(ValueError):
            clean_assets(assets().assign(odometer=mileage))

@pytest.mark.parametrize("extra",["../outside.csv","fleet_vehicles.csv","unexpected.txt"])
def test_zip_rejects_unexpected_and_duplicate_names(extra):
    b=io.BytesIO()
    with zipfile.ZipFile(b,"w") as z:
        z.writestr("fleet_vehicles.csv",assets().to_csv(index=False))
        z.writestr("fleet_services.csv",services().to_csv(index=False))
        z.writestr(extra,"bad")
    with pytest.raises(ValueError,match="unexpected or duplicate"):
        import_workspace(b.getvalue())

def test_hash_cache_reuses_and_invalidates(tmp_path):
    p=tmp_path/"summary.csv"
    p.write_text("a\n1\n")
    snap._digest_file.cache_clear()
    first=snap.snapshot_version(tmp_path)
    misses=snap._digest_file.cache_info().misses
    assert snap.snapshot_version(tmp_path)==first
    assert snap._digest_file.cache_info().misses==misses
    p.write_text("a\n2\n")
    assert snap.snapshot_version(tmp_path)!=first

def test_malformed_later_recall_row_rejected():
    good=dict(NHTSACampaignNumber="20V123",Component="BRAKES",Summary="x",Consequence="x",Remedy="x")
    with pytest.raises(ValueError,match="schema"):
        parse_recall_response({"results":[good,{"NHTSACampaignNumber":"bad"}]})

def test_invalid_ownership_horizon():
    args=dict(purchase_price=10000,resale_value=3000,miles_per_year=10000,mpg=20,fuel_price=3,
              insurance_annual=1000,maintenance_per_mile=.1,repairs_annual=100,other_annual=500)
    for horizon in (float("nan"),float("inf"),2.5):
        with pytest.raises(ValueError):
            annual_ownership_cost(ownership_years=horizon,**args)
