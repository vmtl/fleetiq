"""Scenario controls added within existing tabs."""
from pathlib import Path
import pandas as pd
import streamlit as st
from advanced_analytics import maintenance_budget,downtime_impact,fleet_expansion
from snapshot_access import read_reference

def render_maintenance_budget(data_dir):
    with st.expander("Time-and-mileage maintenance budget",expanded=False):
        st.caption("Choose an applicable exact-year task and enter known service history. This is a scenario at documented limits, not a service diagnosis.")
        try:
            catalog=read_reference(Path(data_dir)/"maintenance_schedules.csv")
            prices=read_reference(Path(data_dir)/"maintenance_cost_refs.csv")
        except (OSError,ValueError,KeyError) as exc:
            st.warning(str(exc)); return
        v=st.selectbox("Budget vehicle",sorted(catalog.vehicle.unique()),key="ab_veh")
        year=st.number_input("Budget model year",2014,2026,2020,key="ab_year")
        rows=catalog.loc[catalog.vehicle.eq(v)&catalog.model_year_start.le(year)&catalog.model_year_end.ge(year)]
        if rows.empty:
            st.info("No exact-year references available."); return
        task=st.selectbox("Budget task",rows.task.tolist(),key="ab_task")
        r=rows.loc[rows.task.eq(task)].iloc[0]
        st.write(f"{r.engine_scope} · {r.operating_condition} · {r.schedule_mode}")
        st.markdown(f"[Manufacturer reference]({r.source_url})")
        applicable=st.checkbox("I confirmed engine, equipment and duty applicability",key="ab_applicable")
        a,b=st.columns(2)
        horizon=a.slider("Budget horizon (months)",1,60,12,key="ab_horizon")
        rate=b.number_input("Expected miles/month",0.,30000.,2000.,key="ab_rate")
        a,b=st.columns(2)
        mileage_known=a.checkbox("Mileage history known",key="ab_mileage_known")
        time_known=b.checkbox("Time history known",key="ab_time_known")
        ms=a.number_input("Miles since service",0.,1000000.,0.,key="ab_ms") if mileage_known else None
        ts=b.number_input("Months since service",0.,600.,0.,key="ab_ts") if time_known else None
        match=prices.loc[prices.vehicle.eq(v)&prices.model_year.eq(year)&prices.task.eq(task)]
        own=st.checkbox("Use my own cost range",key="ab_own")
        low=high=None
        if own:
            a,b=st.columns(2)
            low=a.number_input("Low per-event budget ($)",0.,100000.,100.,key="ab_low")
            high=b.number_input("High per-event budget ($)",0.,100000.,200.,key="ab_high")
        elif not match.empty:
            p=match.iloc[0]
            low=float(p.low_usd);high=float(p.high_usd)
            st.markdown(f"[Published estimate]({p.source_url}): \${low:,.0f}–\${high:,.0f}; {p.reference_configuration}.")
        else:
            st.info("No matching price reference. Unpriced events remain unknown.")
        try:
            result=maintenance_budget(interval_miles=r.interval_miles,interval_months=r.interval_months,
              mode=r.schedule_mode,horizon_months=horizon,monthly_miles=rate,miles_since=ms,months_since=ts,
              low=low,high=high,applicable=applicable)
            st.write(result["status"])
            st.dataframe(pd.DataFrame([result]),hide_index=True)
        except ValueError as exc:
            st.warning(str(exc))
        st.caption("One task at a time; do not add mutually exclusive duty schedules or duplicate reserves. Recurring scenarios assume immediate service and constant utilization.")

def render_downtime(data_dir):
    with st.expander("Repair and downtime stress test",expanded=False):
        refs=read_reference(Path(data_dir)/"repair_costs.csv")
        names=(refs.vehicle+" — "+refs.repair_operation).tolist()
        selected=st.selectbox("Repair price reference",names,key="ab_repair")
        row=refs.iloc[names.index(selected)]
        st.markdown(f"[Published reference]({row.source_url}) — {row.reference_configuration}")
        a,b=st.columns(2)
        override=st.checkbox("Override published repair range",key="ab_override")
        low=a.number_input("Repair low ($)",0.,100000.,float(row.low_usd),key="ab_repair_low") if override else float(row.low_usd)
        high=b.number_input("Repair high ($)",0.,100000.,float(row.high_usd),key="ab_repair_high") if override else float(row.high_usd)
        days=a.number_input("Unavailable days",0.,365.,3.,key="ab_days")
        contribution=b.number_input("Lost contribution/day before recovery ($)",0.,100000.,200.,key="ab_contrib")
        replacement=a.number_input("Replacement vehicle/day ($)",0.,100000.,0.,key="ab_replacement")
        recovered=b.slider("Contribution recovered (%)",0,100,0,key="ab_recover")
        try:
            result=downtime_impact(repair_low=low,repair_high=high,days=days,contribution_per_day=contribution,
                replacement_daily_cost=replacement,recovered_fraction=recovered/100)
            st.dataframe(pd.DataFrame([result]),hide_index=True)
        except ValueError as exc:
            st.warning(str(exc))
        st.caption("Incremental cost and lost net contribution, not lost gross revenue. No event probability or expected failure frequency is inferred.")

def render_fleet_expansion():
    with st.expander("Fleet expansion simulator",expanded=False):
        st.caption("Hypothetical identical vehicles. Fixed vehicle costs continue for all 52 weeks; variable operations occur during active weeks.")
        a,b,c=st.columns(3)
        n=a.slider("Fleet size",1,50,3,key="ab_fleet_size")
        weeks=b.slider("Operating weeks/year",0,52,50,key="ab_weeks")
        routes=c.number_input("Scheduled routes per van/week",0,30,5,key="ab_routes")
        a,b,c=st.columns(3)
        missed=a.number_input("Missed routes per van/week",0,30,1,key="ab_missed")
        rev=b.number_input("Revenue/completed route ($)",0.,10000.,400.,key="ab_rev")
        labor=c.number_input("Driver cost/completed route ($)",0.,10000.,160.,key="ab_labor")
        a,b,c=st.columns(3)
        miles=a.number_input("Driven miles per van/active week",0.,10000.,500.,key="ab_miles")
        mpg=b.number_input("Fleet MPG",1.,100.,15.,key="ab_mpg")
        fuel=c.number_input("Fleet fuel price ($/gal)",0.,20.,3.5,key="ab_fuel")
        a,b,c=st.columns(3)
        maint=a.number_input("Maintenance + repair reserve $/mile",0.,5.,.12,key="ab_maint")
        fixed=b.number_input("Fixed cash costs per van/week ($)",0.,10000.,250.,key="ab_fixed")
        overhead=c.number_input("Shared monthly overhead ($)",0.,100000.,500.,key="ab_overhead")
        a,b=st.columns(2)
        acquisition=a.number_input("Acquisition cash per van ($)",0.,300000.,5000.,key="ab_acq")
        reserve=b.number_input("Opening cash reserve per van ($)",0.,300000.,5000.,key="ab_reserve")
        try:
            results=[]
            for count in sorted({1,n,max(1,n-1),min(50,n+1)}):
                r=fleet_expansion(vehicles=count,operating_weeks=weeks,scheduled_routes=routes,missed_routes=missed,
                    revenue_per_route=rev,driver_per_route=labor,weekly_miles=miles,mpg=mpg,fuel_price=fuel,
                    maintenance_per_mile=maint,fixed_per_vehicle_week=fixed,shared_monthly=overhead,
                    acquisition_cash_per_vehicle=acquisition,opening_reserve_per_vehicle=reserve)
                results.append({"Vehicles":count,**r})
            table=pd.DataFrame(results)
            st.dataframe(table,hide_index=True)
            st.bar_chart(table.set_index("Vehicles")[["annual_revenue","annual_expenses","annual_contribution"]])
            st.download_button("Download fleet expansion scenario",table.to_csv(index=False),"fleetiq_fleet_expansion.csv","text/csv",key="ab_fleet_export")
        except ValueError as exc:
            st.warning(str(exc))
        st.caption("Startup cash is separate from annual cash contribution; no tax, demand growth or capital financing is assumed. Include loan payments in fixed cash costs, not again in annual expenses.")
