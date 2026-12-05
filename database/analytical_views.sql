CREATE VIEW complaint_summary AS
SELECT vehicle, vehicle_class, model_year, count(DISTINCT odi_number) AS complaint_count,
 count(*) AS component_records
FROM stage_complaints GROUP BY ALL;
CREATE VIEW component_counts AS
SELECT f.vehicle, f.model_year, b.component, count(*) AS complaints
FROM fact_complaint f JOIN bridge_complaint_component b USING (odi_number)
GROUP BY ALL;
CREATE VIEW annual_sales AS
SELECT * FROM fact_sales WHERE selection_status='selected'
 AND comparison_eligibility='annual_sales_only' AND us_sales>0
 AND isfinite(us_sales);
CREATE VIEW annual_complaint_counts AS
SELECT vehicle, year(received_date) AS report_year, count(*) AS complaints
FROM fact_complaint WHERE received_date IS NOT NULL GROUP BY ALL;
CREATE VIEW fact_problem AS SELECT * FROM stage_problem_analysis;
CREATE VIEW fact_maintenance AS SELECT * FROM stage_maintenance_schedules;
CREATE VIEW fact_maintenance_cost AS SELECT * FROM stage_maintenance_cost_refs;
CREATE VIEW fact_repair_cost AS SELECT * FROM stage_repair_costs;
CREATE VIEW dim_component AS SELECT DISTINCT component FROM bridge_complaint_component;

-- Raw receipt dates preserve the existing age-comparison cohort semantics.
CREATE VIEW complaint_age_observations AS
SELECT DISTINCT vehicle, cast(model_year AS INTEGER) AS model_year, odi_number,
 year(try_strptime(date_received,'%Y%m%d')) - cast(model_year AS INTEGER) AS approx_age,
 year(try_strptime(date_received,'%Y%m%d')) AS receipt_year
FROM stage_complaints WHERE odi_number IS NOT NULL AND vehicle IS NOT NULL;
