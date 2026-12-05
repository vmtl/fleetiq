"""Versioned public-data access; uploads never enter the analytical snapshot."""
from pathlib import Path
import hashlib
import io
import logging
import os
import tempfile
from functools import lru_cache
import pandas as pd
import streamlit as st

LOG = logging.getLogger(__name__)
PUBLIC = frozenset(("complaints","summary","problem_analysis","problem_summary","sales","sales_clean",
                    "sales_selection","sales_verification","maintenance_schedules","maintenance_cost_refs",
                    "repair_costs","model_inventory","unmatched_models"))
META = ("refresh_status.json","data_quality.json","sales_quality_report.json")
ROOT = Path(__file__).resolve().parent

@lru_cache(maxsize=128)
def _digest_file(path, signature):
    # Cache by filesystem identity, size and nanosecond modification/change time.
    # The builder still independently hashes source bytes before and after build.
    return hashlib.sha256(Path(path).read_bytes()).digest()

def _signature(path):
    try:
        s=path.stat()
        return (s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns)
    except FileNotFoundError:
        return None

def snapshot_version(data_dir):
    root=Path(data_dir)
    paths=[root/name for name in sorted([*(x+".csv" for x in PUBLIC),*META])]
    paths.extend(ROOT/"database"/name for name in ("analytical_schema.sql","analytical_views.sql","build_database.py"))
    digest=hashlib.sha256()
    for p in paths:
        signature=_signature(p)
        digest.update(p.name.encode())
        digest.update(_digest_file(str(p.resolve()),signature) if signature is not None else b"<missing>")
    return digest.hexdigest()

@st.cache_resource(show_spinner=False,max_entries=4)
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

@st.cache_data(show_spinner=False,max_entries=128)
def _parsed_reference(database, version, name, options):
    frame=_raw(database,version,name)
    return pd.read_csv(io.StringIO(frame.to_csv(index=False)),**options)

def read_reference(path, **kwargs):
    """Preserve pandas CSV inference and options using source text from SQL staging."""
    p=Path(path)
    if p.suffix!=".csv" or p.stem not in PUBLIC:
        return pd.read_csv(path,**kwargs)
    version=snapshot_version(p.parent)
    db=_database(p.parent,version)
    if db:
        try:
            return _parsed_reference(db,version,p.stem,kwargs)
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

def age_cohort_counts(directory, complaints, vehicles, start, end, max_age, cutoff_year):
    if start>end or max_age<0 or end+max_age>=cutoff_year:
        raise ValueError("Incomplete or invalid age observation window")
    db=_database(directory,snapshot_version(directory)) if directory is not None else None
    if db:
        try:
            from data_access import age_cohort_counts as sql_counts
            return sql_counts(db,vehicles,start,end,max_age,cutoff_year)
        except Exception as exc:
            if os.environ.get("FLEETIQ_BACKEND")=="strict":
                raise
            LOG.warning("Age cohort query failed; using pandas: %s",exc)
    c=complaints.copy()
    c["model_year"]=pd.to_numeric(c.model_year,errors="coerce")
    c["receipt_year"]=pd.to_datetime(c.received_date,errors="coerce").dt.year
    c["approx_age"]=c.receipt_year-c.model_year
    c=c.loc[c.vehicle.isin(vehicles)&c.model_year.between(start,end)&
            c.approx_age.between(0,max_age)&c.receipt_year.lt(cutoff_year)&c.odi_number.notna()]
    return c.groupby(["vehicle","approx_age"],as_index=False).agg(
        reports=("odi_number","nunique"),reporting_model_years=("model_year","nunique")).sort_values(["vehicle","approx_age"]).reset_index(drop=True)

def analytical_database(directory):
    """Resolve the public snapshot for curated engineering queries; CSV mode returns None."""
    return _database(directory,snapshot_version(directory))
