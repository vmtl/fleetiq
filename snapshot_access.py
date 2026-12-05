"""Versioned public-data access; uploads never enter the analytical snapshot."""
from pathlib import Path
import hashlib
import io
import logging
import os
import tempfile
import pandas as pd
import streamlit as st

LOG = logging.getLogger(__name__)
PUBLIC = frozenset(("complaints","summary","problem_analysis","problem_summary","sales","sales_clean",
                    "sales_selection","sales_verification","maintenance_schedules","maintenance_cost_refs",
                    "repair_costs","model_inventory","unmatched_models"))
META = ("refresh_status.json","data_quality.json","sales_quality_report.json")
ROOT = Path(__file__).resolve().parent

def snapshot_version(data_dir):
    root=Path(data_dir)
    digest=hashlib.sha256()
    for name in sorted([*(x+".csv" for x in PUBLIC),*META]):
        p=root/name
        digest.update(name.encode())
        digest.update(p.read_bytes() if p.is_file() else b"<missing>")
    for p in (ROOT/"database/analytical_schema.sql",ROOT/"database/analytical_views.sql",ROOT/"database/build_database.py"):
        digest.update(p.read_bytes())
    return digest.hexdigest()

@st.cache_resource(show_spinner=False)
def _snapshot(directory, version):
    from database.build_database import build
    # A separate file per snapshot avoids replacing an open reader's database.
    folder=Path(tempfile.mkdtemp(prefix="fleetiq-"))
    target=folder/"snapshot.duckdb"
    build(Path(directory),target)
    if snapshot_version(directory)!=version:
        raise ValueError("Source changed while building snapshot")
    return str(target)

def _database(directory, version):
    if os.environ.get("FLEETIQ_BACKEND","duckdb").lower()=="csv":
        return None
    try:
        return _snapshot(str(Path(directory).resolve()),version)
    except Exception as exc:
        if os.environ.get("FLEETIQ_BACKEND")=="strict":
            raise
        LOG.warning("DuckDB unavailable; using CSV: %s",exc)
        return None

def backend_status(directory):
    return "DuckDB" if _database(directory,snapshot_version(directory)) else "CSV fallback"

@st.cache_data(show_spinner=False,max_entries=128)
def _raw(database, version, name):
    from data_access import query
    return query(database,f'SELECT * FROM stage_{name} ORDER BY rowid')

def read_reference(path, **kwargs):
    """Preserve pandas CSV inference and options using source text from SQL staging."""
    p=Path(path)
    if p.suffix!=".csv" or p.stem not in PUBLIC:
        return pd.read_csv(path,**kwargs)
    version=snapshot_version(p.parent)
    db=_database(p.parent,version)
    if db:
        try:
            frame=_raw(db,version,p.stem)
            # All-varchar staging retains leading zeros and original source text.
            # Reparse to preserve existing pandas inference and NA semantics.
            return pd.read_csv(io.StringIO(frame.to_csv(index=False)),**kwargs)
        except Exception as exc:
            if os.environ.get("FLEETIQ_BACKEND")=="strict":
                raise
            LOG.warning("Snapshot read failed; using CSV: %s",exc)
    return pd.read_csv(path,**kwargs)

def sales_totals(directory,start,end):
    db=_database(directory,snapshot_version(directory))
    if db:
        try:
            from data_access import reporting_index
            result=reporting_index(db,int(start),int(end))
            return result.set_index("vehicle")["sales_units"].rename("units")
        except Exception:
            if os.environ.get("FLEETIQ_BACKEND")=="strict":
                raise
    sales=pd.read_csv(Path(directory)/"sales_selection.csv")
    sales["calendar_year"]=pd.to_numeric(sales.calendar_year,errors="coerce")
    sales["us_sales"]=pd.to_numeric(sales.us_sales,errors="coerce")
    sales=sales.loc[sales.calendar_year.between(start,end)&sales.selection_status.eq("selected")&
                    sales.comparison_eligibility.eq("annual_sales_only")&sales.us_sales.gt(0)]
    if sales.duplicated(["vehicle","calendar_year"]).any():
        raise ValueError("Duplicate selected annual sales key")
    totals=sales.groupby("vehicle").agg(units=("us_sales","sum"),years=("calendar_year","nunique"))
    return totals.loc[totals.years.eq(end-start+1),"units"]

def report_counts(directory,start,end,complaints):
    # The caller may supply a filtered cohort; preserve that scope in pandas.
    return complaints.groupby("vehicle").odi_number.nunique()
