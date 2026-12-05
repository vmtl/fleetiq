"""Additional decision support within existing ownership and fleet tabs."""
from pathlib import Path
import pandas as pd
import streamlit as st
from decision_support import horizon_comparison, sensitivity_grid, route_break_even, procurement_evidence
from snapshot_access import read_reference
from advanced_analytics import rank_procurement

VANS=("Ford Transit","Ram ProMaster","Mercedes Sprinter","Chevrolet Express")

def render_procurement(data_dir, complaints):
    with st.expander("Procurement decision matrix and 3/5-year scenarios", expanded=False):
        st.caption("Illustrative editable inputs, not quotes, reliability ranks or predicted resale. Compare like-for-like configurations.")
        selected=st.multiselect("Procurement candidates",VANS,default=list(VANS[:2]),key="ds_candidates")
        year=st.number_input("Procurement model year",2014,2026,2020,key="ds_year")
        if not selected:
            st.info("Select a candidate."); return
        try:
            schedules=read_reference(Path(data_dir)/"maintenance_schedules.csv")
            repairs=read_reference(Path(data_dir)/"repair_costs.csv")
            evidence=procurement_evidence(complaints,schedules,repairs,selected,year)
            st.dataframe(evidence,hide_index=True)
        except (ValueError,OSError,KeyError) as exc:
            st.warning(f"Evidence matrix unavailable: {exc}")
        st.caption("Blank report counts mean no matched reports, not proven zero failures. Repair references are model-family estimates, not exact-year quotes.")
        a,b,c=st.columns(3)
        miles=a.number_input("Procurement annual miles",0,250000,25000,key="ds_miles")
        fuel=b.number_input("Procurement fuel $/gal",0.,20.,3.50,key="ds_fuel")
        other=c.number_input("Other annual ownership costs ($)",0.,100000.,1000.,key="ds_other")
        shared={"miles_per_year":miles,"fuel_price":fuel,"other_annual":other}
        candidates={}
        for v in selected:
            st.markdown("**"+v+"**")
            k="ds_"+v.replace(" ","_")
            a,b,c,d=st.columns(4)
            purchase=a.number_input("Purchase ($)",0.,300000.,35000.,key=k+"_purchase")
            mpg=b.number_input("MPG",1.,100.,15.,key=k+"_mpg")
            insurance=c.number_input("Insurance/year ($)",0.,100000.,6000.,key=k+"_ins")
            maint=d.number_input("Planned maintenance $/mile",0.,5.,.10,key=k+"_maint")
            a,b,c=st.columns(3)
            repairs=a.number_input("Repair reserve/year ($)",0.,100000.,2000.,key=k+"_repair")
            downtime=b.number_input("Downtime days/year",0.,365.,5.,key=k+"_days")
            daycost=c.number_input("Incremental cost/day ($)",0.,10000.,150.,key=k+"_daycost")
            a,b,c,d=st.columns(4)
            r3=a.number_input("3-year resale ($)",0.,300000.,min(purchase,16000.),key=k+"_r3")
            r5=b.number_input("5-year resale ($)",0.,300000.,min(purchase,10000.),key=k+"_r5")
            i3=c.number_input("3-year interest + fees ($)",0.,100000.,0.,key=k+"_i3")
            i5=d.number_input("5-year interest + fees ($)",0.,100000.,0.,key=k+"_i5")
            candidates[v]={"annual":{"purchase_price":purchase,"mpg":mpg,"insurance_annual":insurance,
                                    "maintenance_per_mile":maint,"repairs_annual":repairs,
                                    "downtime_days_annual":downtime,"downtime_cost_day":daycost},
                           "resale_3":r3,"resale_5":r5,"interest_3":i3,"interest_5":i5}
        try:
            table=horizon_comparison(shared,candidates)
            st.dataframe(table,hide_index=True)
            st.markdown("##### Procurement constraints")
            a,b,c,d=st.columns(4)
            rank_year=a.radio("Ranking horizon",[3,5],key="ab_rank_year")
            cap=b.number_input("Maximum purchase ($)",0.,300000.,50000.,key="ab_rank_cap")
            annual=c.number_input("Maximum annual cost ($)",0.,1000000.,30000.,key="ab_rank_annual")
            minimum=d.number_input("Minimum MPG",0.,100.,10.,key="ab_rank_mpg")
            ranking=rank_procurement(shared,candidates,years=rank_year,max_purchase=cap,max_annual=annual,min_mpg=minimum)
            st.dataframe(ranking,hide_index=True)
            st.caption("Feasible candidates ranked by scenario term cost only; ties share rank. This is not a reliability or investment recommendation.")
            st.download_button("Download procurement assumptions and scenarios",
                pd.DataFrame([{**{"Vehicle":v},**shared,**cfg["annual"],**{k:x for k,x in cfg.items() if k!="annual"}} for v,cfg in candidates.items()]).merge(table,on="Vehicle").to_csv(index=False),
                "fleetiq_procurement.csv","text/csv",key="ds_export")
            v=st.selectbox("Sensitivity candidate",selected,key="ds_sensitivity_candidate")
            years=st.radio("Sensitivity horizon",[3,5],horizontal=True,key="ds_sensitivity_year")
            cfg=candidates[v]
            base={**shared,**cfg["annual"],"ownership_years":years,"resale_value":cfg[f"resale_{years}"],"financing_total":cfg[f"interest_{years}"]}
            grid=sensitivity_grid(base,[max(0,fuel-1),fuel,fuel+1],[max(0,miles-10000),miles,miles+10000])
            st.markdown("##### Fuel and utilization sensitivity")
            st.dataframe(grid.drop_duplicates(),hide_index=True)
            st.caption("Annual cost includes depreciation, interest/fees, planned maintenance, repair reserve and incremental downtime. No financing principal double-count. Inputs are constant across each horizon; no inflation or discounting.")
        except ValueError as exc:
            st.warning(str(exc))

def render_break_even():
    with st.expander("Delivery break-even and downtime scenarios",expanded=False):
        st.caption("Separate weekly cash scenario; do not add to depreciation-based ownership totals.")
        a,b,c=st.columns(3)
        routes=a.number_input("Planned weekly routes",0,30,5,key="ds_routes")
        missed=b.number_input("Missed weekly routes",0,30,0,key="ds_missed")
        revenue=c.number_input("Revenue/route ($)",0.,10000.,350.,key="ds_revenue")
        a,b,c=st.columns(3)
        driven=a.number_input("Total weekly miles driven",0.,10000.,750.,key="ds_driven")
        paid=b.number_input("Paid weekly miles",0.,10000.,600.,key="ds_paid")
        mpg=c.number_input("Route fuel efficiency (MPG)",1.,100.,15.,key="ds_route_mpg")
        a,b,c,d=st.columns(4)
        fuel=a.number_input("Route fuel $/gal",0.,20.,3.50,key="ds_route_fuel")
        maintenance=b.number_input("Maintenance + repair reserve $/mile",0.,5.,.12,key="ds_route_maint")
        driver=c.number_input("Labor/completed route ($)",0.,5000.,170.,key="ds_driver")
        fixed=d.number_input("Weekly fixed cash cost ($)",0.,20000.,350.,key="ds_fixed")
        try:
            r=route_break_even(scheduled_routes=routes,missed_routes=missed,miles_driven=driven,paid_miles=paid,
                fuel_price=fuel,mpg=mpg,maintenance_per_mile=maintenance,driver_per_route=driver,
                fixed_weekly=fixed,revenue_per_route=revenue)
            st.dataframe(pd.DataFrame([r]),hide_index=True)
            st.caption("Break-even mileage is maximum driven miles at unchanged completed route revenue, not a forecast of demand. Missing denominators remain unavailable; missed routes can still incur driven mileage.")
        except ValueError as exc:
            st.warning(str(exc))
