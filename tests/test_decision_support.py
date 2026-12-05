import pytest
import pandas as pd
from decision_support import horizon_comparison,sensitivity_grid,route_break_even,procurement_evidence

BASE=dict(purchase_price=35000,resale_value=10000,ownership_years=5,miles_per_year=25000,mpg=15,
          fuel_price=3.5,insurance_annual=6000,maintenance_per_mile=.1,repairs_annual=2000,other_annual=1000)

def test_horizon_uses_distinct_resale_and_interest():
    shared={k:v for k,v in BASE.items() if k not in ("purchase_price","resale_value","ownership_years","mpg")}
    r=horizon_comparison(shared,{"Van":{"annual":{"purchase_price":35000,"mpg":15},
        "resale_3":16000,"resale_5":10000,"interest_3":1000,"interest_5":2000}})
    assert r.Years.tolist()==[3,5]
    operating=25000/15*3.5+6000+2500+2000+1000
    assert r.iloc[0]["Term cost ($)"]==pytest.approx(20000+3*operating,abs=.01)
    assert r.iloc[1]["Term cost ($)"]==pytest.approx(27000+5*operating,abs=.01)

def test_sensitivity_fuel_and_zero_miles():
    g=sensitivity_grid(BASE,[3,4],[0,15000])
    assert len(g)==4
    a=g[(g["Annual miles"]==15000)&(g["Fuel ($/gal)"]==3)].iloc[0]
    b=g[(g["Annual miles"]==15000)&(g["Fuel ($/gal)"]==4)].iloc[0]
    assert b["Annual cost ($)"]-a["Annual cost ($)"]==1000
    assert g.loc[g["Annual miles"]==0,"Cost/mile ($)"].isna().all()

def route(**updates):
    return route_break_even(**{**dict(scheduled_routes=5,missed_routes=1,miles_driven=500,paid_miles=400,
        fuel_price=4,mpg=10,maintenance_per_mile=.1,driver_per_route=160,fixed_weekly=250,revenue_per_route=400),**updates})

def test_route_break_even():
    r=route()
    assert r["weekly_cost"]==1140
    assert r["weekly_contribution"]==460
    assert r["break_even_per_route"]==285
    assert r["break_even_per_paid_mile"]==2.85
    assert r["max_break_even_driven_miles"]==1420

def test_no_denominator_or_unviable_route():
    r=route(missed_routes=5,paid_miles=0)
    assert r["break_even_per_route"] is None
    assert r["break_even_per_paid_mile"] is None
    assert r["max_break_even_driven_miles"] is None

@pytest.mark.parametrize("changes",[{"mpg":0},{"paid_miles":501},{"missed_routes":6},{"fuel_price":float("nan")}])
def test_invalid_route_inputs(changes):
    with pytest.raises(ValueError):
        route(**changes)

def test_evidence_uses_distinct_odi_and_exact_year():
    c=pd.DataFrame({"vehicle":["Van","Van"],"model_year":[2020,2020],"odi_number":["1","1"]})
    m=pd.DataFrame({"vehicle":["Van","Van"],"model_year_start":[2020,2019],"model_year_end":[2020,2019],"task":["oil","brakes"],"schedule_mode":["advisory","recurring"]})
    p=pd.DataFrame({"vehicle":["Van"]})
    r=procurement_evidence(c,m,p,["Van","Other"],2020)
    assert r.iloc[0]["Distinct reports"]==1
    assert r.iloc[0]["Documented non-advisory tasks"]==0
    assert pd.isna(r.iloc[1]["Distinct reports"])
