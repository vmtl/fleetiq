"""Employer-facing evidence explorer. Only curated SQL can be executed."""
from pathlib import Path
import json
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from engineering_explorer import CORE, DEMOS, catalog, schema_details, relationships, manifest, execute_demo, quality_checks, benchmark
from snapshot_access import analytical_database, snapshot_version
from quality_coverage import audit
from evaluate_narratives import evaluate

ROOT=Path(__file__).resolve().parent
LINEAGE=[
("NHTSA bulk archive","refresh_data.py","complaints.csv / summary.csv","ODI × component / vehicle × model year","stage_complaints / complaint_summary","Vehicle Intelligence"),
("NHTSA model inventory","refresh_data.py","model_inventory.csv / unmatched_models.csv","Model-year inventory / review candidates","stage_model_inventory / stage_unmatched_models","Engineering coverage"),
("complaints.csv","analyze_complaints.py","problem_analysis.csv / problem_summary.csv","One ODI / vehicle × model year × issue","fact_complaint / bridge_complaint_issue / fact_problem","Problem Intelligence"),
("Manufacturer and third-party sales disclosures","clean_sales.py / sales verification and selection ledgers","sales.csv / sales_clean.csv / sales_verification.csv / sales_selection.csv","Vehicle × calendar year","fact_sales / annual_sales","Calendar-year market context"),
("Manufacturer service manuals","Scoped reference catalog curation","maintenance_schedules.csv","Vehicle × year range × service task","fact_maintenance","Maintenance Intelligence"),
("Published price estimates","Scoped reference catalog curation","maintenance_cost_refs.csv / repair_costs.csv","Vehicle × model year × task / model family × repair","fact_maintenance_cost / fact_repair_cost","Maintenance and repair budgeting"),
("Validated CSV and JSON files","database/build_database.py","Local derived .duckdb snapshot","File SHA-256 / constrained analytical tables","snapshot_manifest","All public analytics"),
]
POSITIONS={"dim_vehicle":(0,2),"fact_complaint":(-1,1),"fact_sales":(1,1),
           "bridge_complaint_component":(-1.65,0),"bridge_complaint_issue":(-.35,0),
           "snapshot_manifest":(1.5,0)}

def _erd(database,selected):
    edges=relationships(database)
    fig=go.Figure()
    for row in edges.itertuples():
        if row.child in POSITIONS and row.parent in POSITIONS:
            a=POSITIONS[row.child]; b=POSITIONS[row.parent]
            fig.add_trace(go.Scatter(x=[a[0],b[0]],y=[a[1],b[1]],mode="lines",
                line=dict(color="#8499b3",width=2),hoverinfo="skip",showlegend=False))
            fig.add_trace(go.Scatter(x=[(a[0]+b[0])/2],y=[(a[1]+b[1])/2],mode="markers+text",
                marker=dict(size=8,color="#38BDF8"),text=["N : 1"],textposition="middle right",
                hovertext=[f"{row.child} → {row.parent}: {', '.join(row.child_columns)}"],hoverinfo="text",showlegend=False))
    fig.add_trace(go.Scatter(x=[POSITIONS[n][0] for n in CORE],y=[POSITIONS[n][1] for n in CORE],
        mode="markers+text",marker=dict(size=22,color=["#38BDF8" if n==selected else "#64748b" for n in CORE],
        line=dict(width=1,color="#cbd5e1")),text=[n.replace("bridge_complaint_","bridge_<br>") for n in CORE],
        textposition="top center",hovertext=list(CORE),hoverinfo="text",showlegend=False))
    fig.update_layout(height=370,margin=dict(l=10,r=10,t=25,b=10),template="plotly_dark",
        xaxis=dict(visible=False,range=[-2.3,2.2]),yaxis=dict(visible=False,range=[-.4,2.55]),
        paper_bgcolor="#121F31",plot_bgcolor="#121F31")
    st.plotly_chart(fig,use_container_width=True)
    st.dataframe(edges,hide_index=True)
    st.caption("Foreign keys introspected from DuckDB; snapshot_manifest is deliberately independent. Arrows in the table show child → parent; lines show many-to-one relationships, not a measured cardinality.")

def _architecture(directory):
    st.markdown("#### Source-to-dashboard pipeline")
    st.markdown("**NHTSA archive → Python ingestion → CSV enrichment → DuckDB validation → shared data access → Streamlit**")
    st.caption("GitHub Actions tests the original baseline, builds the candidate, validates fresh ingestion, and publishes only a validated development snapshot. CSV is authoritative; DuckDB is derived.")
    status=json.loads((Path(directory)/"refresh_status.json").read_text())
    a,b,c=st.columns(3)
    for col,label,key in zip((a,b,c),("Source rows scanned","Matched component rows","Distinct complaint IDs"),("rows_scanned","matched_rows","unique_complaints")):
        col.metric(label,f"{status[key]:,}")
    st.caption(f"Source refresh: {status['last_updated']} · [NHTSA archive]({status['source']})")
    st.markdown("#### Dataset lineage and grain")
    lineage=pd.DataFrame(LINEAGE,columns=["Source","Transformation","Source artifacts","Grain","Analytical objects","Consumer"])
    st.dataframe(lineage,hide_index=True)
    st.download_button("Download lineage CSV",lineage.to_csv(index=False),"fleetiq_lineage.csv","text/csv",key="eng_lineage_export")
    st.code("python refresh_data.py\npython analyze_complaints.py\npython -m database.build_database --output /tmp/fleetiq.duckdb\npython -m pytest -q",language="bash")
    if st.checkbox("Inspect current snapshot manifest",key="eng_manifest"):
        db=analytical_database(directory)
        if db:
            m=manifest(db,directory)
            st.dataframe(m,hide_index=True)
            st.caption("SHA-256 hashes are read from the database and compared against current source bytes.")
        else:
            st.info("Manifest is available when DuckDB is enabled.")

def _schema(db):
    objects=catalog(db)
    st.markdown("#### Live database catalog")
    a,b,c=st.columns(3)
    a.metric("Constrained core tables",int(objects.table_name.isin(CORE).sum()))
    b.metric("Staging tables",int(objects.table_name.str.startswith("stage_").sum()))
    c.metric("Analytical views",int(objects.table_type.eq("VIEW").sum()))
    name=st.selectbox("Inspect analytical object",objects.table_name.tolist(),index=objects.table_name.tolist().index("fact_complaint"),key="eng_object")
    cols,keys,rows=schema_details(db,name)
    st.metric("Current object rows",f"{rows:,}")
    st.dataframe(cols,hide_index=True)
    st.markdown("**Declared constraints**")
    st.dataframe(keys,hide_index=True)
    st.markdown("#### Entity relationship diagram")
    _erd(db,name)
    st.caption("Select any table or view above to inspect its live types, nullable columns, declared constraints and row count. Views and staging tables are not depicted as enforced foreign-key relationships.")

def _sql(db,directory):
    st.markdown("#### Execute actual analytical SQL")
    name=st.selectbox("Query example",list(DEMOS),key="eng_query")
    info=DEMOS[name]
    st.caption(info["description"])
    status=json.loads((Path(directory)/"refresh_status.json").read_text())
    cutoff=int(status["last_updated"][:4])
    max_year=min(cutoff-4 if name=="Approximate-age cohorts" else cutoff-1,2100)
    a,b=st.columns(2)
    start=a.number_input(info["year_kind"]+" start",2014,max_year,min(2018,max_year),key="eng_start_"+name)
    end=b.number_input(info["year_kind"]+" end",2014,max_year,min(2021,max_year),key="eng_end_"+name)
    st.code(info["sql"],language="sql")
    try:
        sql,params,result=execute_demo(db,name,int(start),int(end),cutoff)
        st.caption(f"Bound parameters: {params} · {len(result):,} result rows · read-only connection")
        st.dataframe(result,hide_index=True)
        st.download_button("Download query result",result.to_csv(index=False),"fleetiq_sql_result.csv","text/csv",key="eng_sql_export")
    except ValueError as exc:
        st.warning(str(exc))
    st.caption("SQL is curated and parameterized. No arbitrary visitor SQL, external-file access, database writes or uploaded fleet records are permitted.")

def _quality(directory):
    st.markdown("#### Current source coverage")
    data=audit(directory)
    s=data["sales"]; m=data["maintenance"]; r=data["repair"]
    a,b,c=st.columns(3)
    a.metric("Selected annual sales",s["selected_annual"])
    b.metric("Manufacturer-verified sales rows",s["manufacturer_verified"])
    c.metric("Selected, not manufacturer verified",s["selected_not_manufacturer_verified"])
    st.write(f"Maintenance references: {m['reference_rows']} · Non-advisory vehicle-year cells: {m['nonadvisory_vehicle_year_cells']} · Fully certified configurations: {m['certified_complete_configurations']} · Repair references: {r['reference_rows']}")
    st.dataframe(pd.DataFrame([{"Classification":k,"Distinct complaint rows":v} for k,v in data["classification"]["complaint_classification_counts"].items()]),hide_index=True)
    st.caption(f"Unmatched review candidates: {data['classification']['unmatched_candidate_rows']} · Candidate source rows: {data['classification']['candidate_source_rows']} (not distinct reports).")
    st.markdown("#### Database integrity checks")
    db=analytical_database(directory)
    if db:
        st.dataframe(quality_checks(db,directory),hide_index=True)
    else:
        st.info("Database checks unavailable in CSV mode; source coverage above remains available.")
    st.markdown("#### Narrative rule evaluation")
    evaluation=evaluate(directory)
    a,b,c=st.columns(3)
    a.metric("Development examples",evaluation["sample_size"])
    b.metric("Specific-symptom precision",f"{evaluation['precision']:.0%}" if evaluation["precision"] is not None else "N/A")
    c.metric("Specific-symptom recall",f"{evaluation['recall']:.0%}" if evaluation["recall"] is not None else "N/A")
    st.dataframe(pd.DataFrame([[evaluation["tp"],evaluation["fn"]],[evaluation["fp"],evaluation["tn"]]],
        index=["Expected specific","Expected not specific"],columns=["Predicted specific","Predicted not specific"]))
    st.dataframe(pd.DataFrame(evaluation["rows"]),hide_index=True)
    st.warning("Convenience sample of assistant-annotated records used during rule development; not independent holdout evidence, population accuracy, or verified mechanical diagnoses.")
    st.caption(" ".join(data["limitations"]))

def _benchmark(db,directory):
    st.markdown("#### Measured query performance")
    st.caption("Compare equivalent complaint summaries on a warm DuckDB connection and a preloaded pandas frame. Each run verifies identical results; setup time is reported separately.")
    repeats=st.slider("Timed repetitions",3,10,5,key="eng_repetitions")
    version=snapshot_version(directory)
    if st.button("Run measured benchmark",key="eng_run_benchmark"):
        st.session_state["eng_benchmark_result"]=(version,repeats,benchmark(db,directory,repeats))
    saved=st.session_state.get("eng_benchmark_result")
    if saved and saved[0]==version and saved[1]==repeats:
        r=saved[2]
        a,b,c=st.columns(3)
        a.metric("DuckDB median",f"{r['sql_median_ms']:.3f} ms")
        b.metric("pandas median",f"{r['pandas_median_ms']:.3f} ms")
        c.metric("Result parity",r["parity"])
        st.dataframe(pd.DataFrame({"DuckDB ms":r["sql_ms"],"pandas ms":r["pandas_ms"]}),hide_index=True)
        st.caption(f"{r['source_rows']:,} input rows · {r['result_rows']:,} result rows · CSV load {r['csv_load_ms']:.3f} ms · DuckDB connect {r['duckdb_connect_ms']:.3f} ms")
        st.caption(f"DuckDB {r['duckdb_version']} · pandas {r['pandas_version']} · Python {r['python_version']} · {r['platform']}")
        st.download_button("Download measured timings",json.dumps(r,indent=2),"fleetiq_benchmark.json","application/json",key="eng_bench_export")
    else:
        st.info("Run the benchmark to measure this environment. No example timings are substituted.")
    st.caption("Timing varies with hardware, versions, caching and workload. This is one aggregation benchmark, not a general database speedup claim.")

def _evidence():
    st.markdown("#### Verified historical CI evidence")
    evidence=json.loads((ROOT/"data/engineering_ci_evidence.json").read_text())
    st.caption(f"Completed {evidence['completed_utc']} · tested commit {evidence['head_sha'][:7]} · published snapshot {evidence['published_snapshot_sha'][:7]}")
    st.markdown(f"[Inspect workflow run {evidence['run_id']}]({evidence['url']})")
    st.dataframe(pd.DataFrame(evidence["jobs"]),hide_index=True)
    for job in evidence["jobs"]:
        st.markdown(f"[{job['name']} — job log]({evidence['url']}/job/{job['id']})")
    st.caption(evidence["scope"])
    st.markdown("[Latest workflow history](https://github.com/vmtl/fleetiq/actions/workflows/validate_v2.yml) · [Development branch](https://github.com/vmtl/fleetiq/tree/release/fleetiq-v2)")
    st.markdown("#### Technical case study")
    case=(ROOT/"docs/ENGINEERING_CASE_STUDY.md").read_text()
    st.markdown(case)
    st.download_button("Download technical case study",case,"FleetIQ-engineering-case-study.md","text/markdown",key="eng_case_export")

def render_engineering_explorer(directory):
    st.markdown("### Data Engineering Explorer")
    st.caption("Inspect actual public datasets, schema, executable queries, validation and runtime measurements. Independent of comparison filters.")
    section=st.radio("Engineering workstream",["Architecture & lineage","Schema & ERD","SQL laboratory",
        "Quality & evaluation","Performance","CI & case study"],horizontal=True,key="eng_section")
    if section=="Architecture & lineage":
        _architecture(directory)
    elif section=="Quality & evaluation":
        _quality(directory)
    elif section=="CI & case study":
        _evidence()
    else:
        db=analytical_database(directory)
        if not db:
            st.info("This workstream requires DuckDB. CSV fallback continues to support existing application features.")
            return
        if section=="Schema & ERD": _schema(db)
        elif section=="SQL laboratory": _sql(db,directory)
        elif section=="Performance": _benchmark(db,directory)
