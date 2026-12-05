"""Read-only parameterized queries; no production UI changes in Phase 2."""
from pathlib import Path
import duckdb

def query(database, sql, params=()):
    # Internal trusted SQL only; never expose arbitrary SQL to website visitors.
    with duckdb.connect(str(Path(database)), read_only=True) as con:
        return con.execute(sql, list(params)).fetchdf()

def complaint_summary(database):
    return query(database, "SELECT * FROM complaint_summary ORDER BY vehicle,vehicle_class,model_year")

def reporting_index(database, start, end):
    if not isinstance(start,int) or not isinstance(end,int) or start>end:
        raise ValueError("Invalid calendar-year window")
    return query(database, """
      WITH eligible AS (
        SELECT vehicle,sum(us_sales) AS sales_units FROM annual_sales
        WHERE calendar_year BETWEEN ? AND ? GROUP BY vehicle
        HAVING count(*) = ?
      ), reports AS (
        SELECT vehicle,sum(complaints) AS reports FROM annual_complaint_counts
        WHERE report_year BETWEEN ? AND ? GROUP BY vehicle
      )
      SELECT e.vehicle,e.sales_units,coalesce(r.reports,0) AS reports,
       1000.0*coalesce(r.reports,0)/e.sales_units AS reporting_index
      FROM eligible e LEFT JOIN reports r USING(vehicle) ORDER BY e.vehicle
    """,(start,end,end-start+1,start,end))
