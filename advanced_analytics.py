"""Deterministic planning models, not empirical cost or failure forecasts."""
from math import floor, isfinite
import pandas as pd
from decision_support import _number, horizon_comparison

def maintenance_budget(*, interval_miles, interval_months, mode, horizon_months,
                       monthly_miles, miles_since=None, months_since=None,
                       low=None, high=None, applicable=False):
    """Scenario: service at first documented limit, reset after service.
    Monitor/conditional caps produce at most one ceiling; advisory never schedules.
    Missing history on any applicable clock prevents a combined schedule.
    """
    mi=_number(interval_miles,"Mileage interval")
    mo=_number(interval_months,"Time interval")
    horizon=_number(horizon_months,"Horizon")
    rate=_number(monthly_miles,"Monthly mileage")
    if mode not in ("recurring","monitor_cap","condition_cap","monitor_event","advisory"):
        raise ValueError("Unknown schedule mode")
    if (low is None)!=(high is None):
        raise ValueError("Supply both cost bounds or neither")
    if low is not None:
        low=_number(low,"Low cost")
        high=_number(high,"High cost")
        if high<low:
            raise ValueError("High cost must be at least low cost")
    if not applicable or mode in ("monitor_event","advisory"):
        return {"status":"Applicability or indicator review required","events":None,"low_usd":None,"high_usd":None,"first_month":None}
    if mi==0 and mo==0:
        raise ValueError("A calculable schedule needs a positive interval")
    if (mi>0 and miles_since is None) or (mo>0 and months_since is None):
        return {"status":"Service history required","events":None,"low_usd":None,"high_usd":None,"first_month":None}
    ms=_number(miles_since,"Miles since service") if miles_since is not None else 0
    ts=_number(months_since,"Months since service") if months_since is not None else 0
    first=[]; cycles=[]
    if mi>0:
        if ms>=mi:
            first.append(0.)
        elif rate>0:
            first.append((mi-ms)/rate)
        if rate>0:
            cycles.append(mi/rate)
    if mo>0:
        first.append(max(0.,mo-ts))
        cycles.append(mo)
    first=min(first) if first else None
    if first is None or first>horizon+1e-9:
        count=0
    elif mode!="recurring" or not cycles:
        count=1
    else:
        count=1+floor((max(0.,horizon-first)+1e-9)/min(cycles))
    status="Scenario at documented limits" if mode=="recurring" else "At most one modeled ceiling; actual service may be earlier"
    return {"status":status,"events":count,"first_month":round(first,3) if first is not None and count else None,
            "low_usd":round(count*low,2) if low is not None else None,
            "high_usd":round(count*high,2) if high is not None else None}

def downtime_impact(*,repair_low,repair_high,days,contribution_per_day,
                    replacement_daily_cost=0,recovered_fraction=0):
    low=_number(repair_low,"Repair low"); high=_number(repair_high,"Repair high")
    days=_number(days,"Days"); contribution=_number(contribution_per_day,"Daily contribution")
    replacement=_number(replacement_daily_cost,"Replacement daily cost")
    recovery=_number(recovered_fraction,"Recovered fraction")
    if high<low or recovery>1 or days>365:
        raise ValueError("Invalid repair range, recovery or annual downtime")
    lost=days*contribution*(1-recovery)
    substitute=days*replacement
    return {"lost_contribution":round(lost,2),"replacement_cost":round(substitute,2),
            "total_low":round(low+lost+substitute,2),"total_high":round(high+lost+substitute,2)}

def fleet_expansion(*,vehicles,operating_weeks,scheduled_routes,missed_routes,revenue_per_route,
                    driver_per_route,weekly_miles,mpg,fuel_price,maintenance_per_mile,
                    fixed_per_vehicle_week,shared_monthly,acquisition_cash_per_vehicle,
                    opening_reserve_per_vehicle):
    vals={k:_number(v,k) for k,v in locals().copy().items()}
    n=vals["vehicles"]; weeks=vals["operating_weeks"]; mpg=vals["mpg"]
    planned=vals["scheduled_routes"]; missed=vals["missed_routes"]
    if n<1 or n!=int(n) or weeks>52 or mpg<=0 or missed>planned:
        raise ValueError("Invalid fleet count, weeks, missed routes or MPG")
    routes=(planned-missed)*weeks*n
    revenue=routes*vals["revenue_per_route"]
    labor=routes*vals["driver_per_route"]
    mileage=n*weeks*vals["weekly_miles"]
    variable=mileage*(vals["fuel_price"]/mpg+vals["maintenance_per_mile"])
    fixed=n*52*vals["fixed_per_vehicle_week"]+12*vals["shared_monthly"]
    expense=labor+variable+fixed
    return {"annual_revenue":round(revenue,2),"annual_expenses":round(expense,2),
            "annual_contribution":round(revenue-expense,2),
            "contribution_margin_pct":round(100*(revenue-expense)/revenue,2) if revenue else None,
            "startup_cash":round(n*(vals["acquisition_cash_per_vehicle"]+vals["opening_reserve_per_vehicle"]),2),
            "completed_routes":routes,"annual_driven_miles":mileage}

def rank_procurement(shared,candidates,*,years,max_purchase,max_annual,min_mpg):
    """Hard constraints and minimum term cost; no opaque scoring."""
    if years not in (3,5):
        raise ValueError("Choose a three- or five-year horizon")
    cap=_number(max_purchase,"Purchase budget"); annual=_number(max_annual,"Annual budget")
    mpg=_number(min_mpg,"Minimum MPG")
    table=horizon_comparison(shared,candidates)
    rows=[]
    for _,r in table.loc[table.Years.eq(years)].iterrows():
        config=candidates[r.Vehicle]["annual"]
        reasons=[]
        if config["purchase_price"]>cap: reasons.append("Purchase budget")
        if r["Annualized cost ($)"]>annual: reasons.append("Annual cost budget")
        if config["mpg"]<mpg: reasons.append("Minimum MPG")
        rows.append({**r.to_dict(),"Feasible":not reasons,"Constraint failures":"; ".join(reasons)})
    out=pd.DataFrame(rows)
    if out.empty:
        return out
    out["Cost rank"]=out["Term cost ($)"].where(out.Feasible).rank(method="min").astype("Int64")
    return out.sort_values(["Feasible","Term cost ($)","Vehicle"],ascending=[False,True,True]).reset_index(drop=True)
