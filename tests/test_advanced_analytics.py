from pathlib import Path
import pandas as pd
import pytest
from advanced_analytics import maintenance_budget,downtime_impact,fleet_expansion,rank_procurement
from snapshot_access import age_cohort_counts

DATA=Path(__file__).resolve().parents[1]/"data"
VANS=["Ford Transit","Ram ProMaster","Mercedes Sprinter","Chevrolet Express"]

@pytest.mark.parametrize("window",[(2018,2021,3),(2015,2019,5),(2020,2024,1)])
def test_sql_age_parity(monkeypatch,window):
    c=pd.read_csv(DATA/"complaints.csv",dtype={"odi_number":"string"})
    c["received_date"]=pd.to_datetime(c.date_received.astype(str),format="%Y%m%d",errors="coerce")
    cutoff=int(c.received_date.dt.year.max())
    monkeypatch.setenv("FLEETIQ_BACKEND","strict")
    a=age_cohort_counts(DATA,c,VANS,*window,cutoff)
    monkeypatch.setenv("FLEETIQ_BACKEND","csv")
    b=age_cohort_counts(DATA,c,VANS,*window,cutoff)
    pd.testing.assert_frame_equal(a,b,check_dtype=False)

def test_age_incomplete_window():
    with pytest.raises(ValueError):
        age_cohort_counts(None,pd.DataFrame(),[],2020,2025,2,2026)

def budget(**kw):
    return maintenance_budget(**{**dict(interval_miles=10000,interval_months=12,mode="recurring",horizon_months=12,
               monthly_miles=2000,miles_since=6000,months_since=3,low=100,high=150,applicable=True),**kw})

def test_maintenance_competing_clocks():
    r=budget()
    assert r["first_month"]==2
    assert r["events"]==3
    assert r["low_usd"]==300 and r["high_usd"]==450
    assert budget(monthly_miles=0)["first_month"]==9
    assert budget(miles_since=11000)["first_month"]==0
    assert budget(miles_since=11000)["events"]==3

def test_maintenance_missing_history_and_monitor():
    assert budget(months_since=None)["events"] is None
    assert budget(mode="advisory")["events"] is None
    assert budget(mode="monitor_cap")["events"]==1
    assert budget(low=None,high=None)["low_usd"] is None
    assert budget(applicable=False)["events"] is None
    assert budget(interval_months=0,months_since=None,monthly_miles=0)["events"]==0
    with pytest.raises(ValueError):
        budget(low=200,high=100)

def test_downtime_recovery():
    r=downtime_impact(repair_low=1000,repair_high=1500,days=3,contribution_per_day=200,
                      replacement_daily_cost=80,recovered_fraction=.5)
    assert r==dict(lost_contribution=300,replacement_cost=240,total_low=1540,total_high=2040)
    with pytest.raises(ValueError):
        downtime_impact(repair_low=100,repair_high=50,days=1,contribution_per_day=0)

def fleet(**kw):
    return fleet_expansion(**{**dict(vehicles=3,operating_weeks=50,scheduled_routes=5,missed_routes=1,
        revenue_per_route=400,driver_per_route=160,weekly_miles=500,mpg=10,fuel_price=4,
        maintenance_per_mile=.1,fixed_per_vehicle_week=250,shared_monthly=500,
        acquisition_cash_per_vehicle=5000,opening_reserve_per_vehicle=5000),**kw})

def test_fleet_cost_and_cash():
    r=fleet()
    assert r["annual_revenue"]==240000
    assert r["annual_expenses"]==178500
    assert r["annual_contribution"]==61500
    assert r["startup_cash"]==30000
    assert fleet(operating_weeks=0)["annual_expenses"]==45000
    assert fleet(operating_weeks=0)["contribution_margin_pct"] is None
    with pytest.raises(ValueError):
        fleet(vehicles=1.5)

def test_procurement_constraints_and_ties():
    shared=dict(miles_per_year=10000,fuel_price=3,insurance_annual=1000,maintenance_per_mile=.1,repairs_annual=0,other_annual=0)
    def candidate(p,mpg):
        return dict(annual=dict(purchase_price=p,mpg=mpg),resale_3=0,resale_5=0,interest_3=0,interest_5=0)
    c={"A":candidate(10000,20),"B":candidate(10000,20),"C":candidate(5000,5),"D":candidate(30000,20)}
    r=rank_procurement(shared,c,years=3,max_purchase=20000,max_annual=20000,min_mpg=10)
    assert r.Vehicle.tolist()[:2]==["A","B"]
    assert r["Cost rank"].dropna().tolist()==[1,1]
    assert r.loc[r.Vehicle.eq("C"),"Constraint failures"].iloc[0]=="Minimum MPG"
    assert r.loc[r.Vehicle.eq("D"),"Constraint failures"].iloc[0]=="Purchase budget"
