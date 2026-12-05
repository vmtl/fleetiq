"""Presentation-only views; metrics derive from the loaded snapshot."""
from pathlib import Path
import json
import pandas as pd
import streamlit as st

def read_status(directory):
    try:
        result=json.loads((Path(directory)/"refresh_status.json").read_text(encoding="utf-8"))
        return result if isinstance(result,dict) else {}
    except (OSError,ValueError):
        return {}

def overview_metrics(complaints):
    return {"reports":int(complaints.odi_number.nunique()),
            "component_rows":len(complaints),
            "platforms":int(complaints.vehicle.nunique()),
            "model_years":int(complaints.model_year.nunique())}

def render_snapshot_overview(complaints, directory):
    st.markdown("### Commercial vehicle intelligence")
    status=read_status(directory)
    data=overview_metrics(complaints)
    st.caption("Entire loaded complaint snapshot · independent of comparison filters")
    cols=st.columns(4)
    for col,label,key in zip(cols,("Distinct complaint IDs","Complaint-component rows","Vehicle platforms","Model years represented"),("reports","component_rows","platforms","model_years")):
        col.metric(label,f"{data[key]:,}")
    date=status.get("last_updated")
    st.caption(f"Source snapshot refreshed: {date or 'Not available'} (UTC) · Model years: {status.get('first_model_year','?')}–{status.get('last_model_year','?')}")
    st.markdown("#### Choose a workflow")
    a,b,c=st.columns(3)
    a.markdown("**Research a vehicle**\n\nCompare reports, reported symptoms and component evidence in Vehicle Intelligence.")
    b.markdown("**Plan operating costs**\n\nUse Maintenance Intelligence and Ownership Economics to assess documented service intervals and scenarios.")
    c.markdown("**Plan a fleet**\n\nUse Fleet Operations for service records, route economics and expansion scenarios.")
    st.divider()
    st.markdown("### Calendar-year market context")

def render_engineering_intro(directory):
    st.markdown("### Data Engineering Explorer")
    st.caption("Architecture overview · detailed SQL, lineage and validation walkthroughs are the next portfolio milestone.")
    status=read_status(directory)
    st.markdown("**Ingestion → Standardization → Complaint enrichment → Validated CSV snapshot → DuckDB → Streamlit**")
    cols=st.columns(3)
    for col,label,key in zip(cols,("Source rows scanned","Matched component rows","Unmatched review candidates"),("rows_scanned","matched_rows","review_candidates")):
        value=status.get(key)
        col.metric(label,f"{value:,}" if isinstance(value,int) else "Not available")
    st.markdown("#### Data assets")
    rows=[("complaints.csv","NHTSA complaint-component records"),("problem_analysis.csv","One row per distinct complaint; narrative enrichment"),("sales_selection.csv","Calendar-year sales decision ledger"),("maintenance_schedules.csv","Scoped manufacturer service references"),("repair_costs.csv","Published repair estimate ranges"),("refresh_status.json","Snapshot ingestion metadata")]
    st.dataframe(pd.DataFrame([{"Dataset":name,"Role":role,"Available":(Path(directory)/name).is_file()} for name,role in rows]),hide_index=True)
    st.markdown("[Source repository](https://github.com/vmtl/fleetiq) · [NHTSA bulk archive](https://static.nhtsa.gov/odi/ffdd/cmpl/FLAT_CMPL.zip)")
    st.info("DuckDB is a reproducible local analytical snapshot. Private fleet workspace uploads are session-only and are not part of the shared public snapshot.")

def render_methodology():
    st.markdown("### About FleetIQ")
    st.write("Commercial vehicle research and decision support, built to demonstrate reproducible data engineering, SQL analytics and operational business intelligence.")
    st.markdown("#### Evidence and interpretation")
    st.dataframe(pd.DataFrame([
      ("NHTSA complaints","Distinct ODI identifiers; multiple component rows may refer to the same report.","Self-reports, not verified failures."),
      ("Calendar-year reporting index","Reports received per 1,000 U.S. vehicles sold in a matched calendar-year window.","Not model-year exposure or a failure rate."),
      ("Approximate age","Receipt calendar year minus model year.","Not actual in-service age; incomplete windows are excluded."),
      ("Narrative classification","Keyword-based symptoms and repair-evidence mentions.","Not verified diagnoses; manual review may be required."),
      ("Maintenance and repair references","Manufacturer schedule scope and published estimate ranges.","Confirm engine, duty, history and configuration; estimates are not invoices."),
      ("Business scenarios","User-entered costs, utilization and financing assumptions.","Not predictive financial or mechanical outcomes."),
      ("Vehicle classification","Nameplate-based commercial chassis grouping.","A chassis designation does not establish completed body type."),
    ],columns=["Metric or source","Definition","Important limitation"]),hide_index=True)
    st.markdown("#### Sources and privacy")
    st.markdown("[NHTSA complaints and recalls](https://www.nhtsa.gov/recalls) · [NHTSA bulk data](https://www.nhtsa.gov/nhtsa-datasets-and-apis) · [Project repository](https://github.com/vmtl/fleetiq)")
    st.write("Individual manufacturer manuals, sales disclosures and cost-reference URLs are retained in their respective feature panels. Missing values are not assumed to be zero. Fleet workspace records remain session-local; export your records before leaving.")
