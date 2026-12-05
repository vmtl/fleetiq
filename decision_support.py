"""Transparent procurement and operating scenarios; no model-specific forecasts."""
from math import isfinite
from itertools import product
import pandas as pd
from ownership_intelligence import annual_ownership_cost

def _number(value, name, minimum=0):
    try:
        n=float(value)
    except (TypeError,ValueError,OverflowError) as exc:
        raise ValueError(f"{name} must be numeric") from exc
    if not isfinite(n) or n<minimum:
        raise ValueError(f"{name} must be finite and at least {minimum}")
    return n

def horizon_comparison(shared, candidates):
    """Each horizon has explicit residual and total interest assumptions."""
    rows=[]
    for vehicle, config in candidates.items():
        for years in (3,5):
            inputs={**shared, **config["annual"], "ownership_years":years,
                    "resale_value":config[f"resale_{years}"],
                    "financing_total":config[f"interest_{years}"]}
            result=annual_ownership_cost(**inputs)
            rows.append({"Vehicle":vehicle,"Years":years,"Term cost ($)":result["term_total"],
                         "Annualized cost ($)":result["annual_cost"],"Cost/mile ($)":result["cost_per_mile"]})
    return pd.DataFrame(rows,columns=["Vehicle","Years","Term cost ($)","Annualized cost ($)","Cost/mile ($)"])

def sensitivity_grid(config, fuel_prices, annual_miles):
    rows=[]
    for fuel,miles in product(fuel_prices,annual_miles):
        fuel=_number(fuel,"Fuel price")
        miles=_number(miles,"Annual miles")
        r=annual_ownership_cost(**{**config,"fuel_price":fuel,"miles_per_year":miles})
        rows.append({"Fuel ($/gal)":fuel,"Annual miles":miles,"Annual cost ($)":r["annual_cost"],
                     "Cost/mile ($)":r["cost_per_mile"]})
    return pd.DataFrame(rows)

def route_break_even(*, scheduled_routes, missed_routes, miles_driven, paid_miles,
                     fuel_price, mpg, maintenance_per_mile, driver_per_route, fixed_weekly,
                     revenue_per_route):
    """Weekly cash/reserve model; paid miles must be a subset of driven miles."""
    values=locals().copy()
    for k,v in values.items():
        values[k]=_number(v,k)
    scheduled=values["scheduled_routes"]
    missed=values["missed_routes"]
    driven=values["miles_driven"]
    paid=values["paid_miles"]
    if missed>scheduled or paid>driven or values["mpg"]<=0:
        raise ValueError("Invalid missed routes, paid mileage or fuel efficiency")
    completed=scheduled-missed
    if completed==0 and paid>0:
        raise ValueError("Paid route miles require completed routes")
    variable_mile=values["fuel_price"]/values["mpg"]+values["maintenance_per_mile"]
    expense=values["fixed_weekly"]+completed*values["driver_per_route"]+driven*variable_mile
    revenue=completed*values["revenue_per_route"]
    margin=revenue-expense
    # At fixed route count and revenue, additional driven miles consume contribution.
    max_miles=(revenue-values["fixed_weekly"]-completed*values["driver_per_route"])/variable_mile if variable_mile>0 else None
    return {"completed_routes":completed,"weekly_cost":round(expense,2),"weekly_revenue":round(revenue,2),
            "weekly_contribution":round(margin,2),
            "break_even_per_route":round(expense/completed,2) if completed else None,
            "break_even_per_paid_mile":round(expense/paid,3) if paid else None,
            "max_break_even_driven_miles":round(max_miles,1) if max_miles is not None and max_miles>=0 else None}

def procurement_evidence(complaints, schedules, repairs, vehicles, year):
    """Evidence dimensions, not an arbitrary score or observed failure rate."""
    rows=[]
    for v in vehicles:
        c=complaints.loc[complaints.vehicle.eq(v)&pd.to_numeric(complaints.model_year,errors="coerce").eq(year)]
        m=schedules.loc[schedules.vehicle.eq(v)&pd.to_numeric(schedules.model_year_start,errors="coerce").le(year)&
                        pd.to_numeric(schedules.model_year_end,errors="coerce").ge(year)]
        r=repairs.loc[repairs.vehicle.eq(v)]
        rows.append({"Vehicle":v,"Model year":year,"Distinct reports":int(c.odi_number.nunique()) if not c.empty else None,
                     "Documented non-advisory tasks":int(m.loc[~m.schedule_mode.eq("advisory"),"task"].nunique()),
                     "Model-family price references":len(r),
                     "Scope":"Complaint counts are not exposure-adjusted; references do not certify full coverage"})
    return pd.DataFrame(rows)
