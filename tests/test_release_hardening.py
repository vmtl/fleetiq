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

def test_workspace_preserves_leading_zero_asset_id():
    a,s=import_workspace(export_workspace(assets(),services()))
    assert a.asset_id.tolist()==["0007"] and s.asset_id.tolist()==["0007"]

def test_workspace_empty_archive_roundtrip():
    from fleet_workspace import empty_assets
    a,s=import_workspace(export_workspace(empty_assets(),empty_services()))
    assert a.empty and s.empty

def test_database_default_fallback_and_strict_failure(monkeypatch,tmp_path):
    p=tmp_path/"summary.csv"
    p.write_text("a\n1\n")
    def fail(*args):
        raise ValueError("forced snapshot failure")
    monkeypatch.setattr(snap,"_snapshot",fail)
    monkeypatch.setenv("FLEETIQ_BACKEND","duckdb")
    assert snap.backend_status(tmp_path)=="CSV fallback"
    assert snap.read_reference(p).a.tolist()==[1]
    monkeypatch.setenv("FLEETIQ_BACKEND","strict")
    with pytest.raises(ValueError,match="forced"):
        snap.read_reference(p)

def test_independent_fleet_cash_reconciliation():
    # 2 vans, 40 active weeks, 3 completed routes per active week each.
    r=fleet_expansion(vehicles=2,operating_weeks=40,scheduled_routes=4,missed_routes=1,
        revenue_per_route=300,driver_per_route=100,weekly_miles=200,mpg=20,
        fuel_price=4,maintenance_per_mile=.1,fixed_per_vehicle_week=100,
        shared_monthly=200,acquisition_cash_per_vehicle=3000,opening_reserve_per_vehicle=2000)
    assert r["annual_revenue"]==72000
    assert r["annual_expenses"]==24000+3200+1600+10400+2400
    assert r["annual_contribution"]==30400
    assert r["startup_cash"]==10000

def test_theme_text_contrast():
    import tomllib
    theme=tomllib.loads((Path(__file__).resolve().parents[1]/".streamlit/config.toml").read_text())["theme"]
    def luminance(color):
        channels=[int(color[i:i+2],16)/255 for i in (1,3,5)]
        linear=[c/12.92 if c<=.04045 else ((c+.055)/1.055)**2.4 for c in channels]
        return sum(c*w for c,w in zip(linear,(.2126,.7152,.0722)))
    for bg in ("backgroundColor","secondaryBackgroundColor"):
        a,b=sorted((luminance(theme["textColor"]),luminance(theme[bg])))
        assert (b+.05)/(a+.05)>=4.5

def test_workspace_empty_services_with_assets():
    a,s=import_workspace(export_workspace(assets(),empty_services()))
    assert a.asset_id.tolist()==["0007"] and s.empty

def test_empty_schema_and_orphan_still_rejected():
    from fleet_workspace import empty_assets
    with pytest.raises(ValueError,match="required"):
        clean_services(pd.DataFrame(),empty_assets())
    with pytest.raises(ValueError,match="unknown"):
        clean_services(services(),empty_assets())
    with pytest.raises(ValueError,match="exceeds"):
        clean_services(services().assign(service_miles=100001),clean_assets(assets()))
