-- Derived public analytics only; never use for private fleet data.
CREATE TABLE dim_vehicle (
 vehicle VARCHAR PRIMARY KEY
);
CREATE TABLE fact_complaint (
 odi_number VARCHAR PRIMARY KEY, vehicle VARCHAR NOT NULL REFERENCES dim_vehicle(vehicle),
 vehicle_class VARCHAR NOT NULL, model_year INTEGER NOT NULL,
 received_date DATE, mileage DOUBLE, description VARCHAR
);
CREATE TABLE bridge_complaint_component (
 odi_number VARCHAR REFERENCES fact_complaint(odi_number), component VARCHAR,
 PRIMARY KEY (odi_number, component)
);
CREATE TABLE bridge_complaint_issue (
 odi_number VARCHAR REFERENCES fact_complaint(odi_number), issue VARCHAR,
 PRIMARY KEY (odi_number, issue)
);
CREATE TABLE fact_sales (
 vehicle VARCHAR REFERENCES dim_vehicle(vehicle), calendar_year INTEGER,
 us_sales DOUBLE, selection_status VARCHAR, comparison_eligibility VARCHAR,
 source_name VARCHAR, source_url VARCHAR, selection_note VARCHAR,
 PRIMARY KEY(vehicle, calendar_year)
);
CREATE TABLE snapshot_manifest (filename VARCHAR PRIMARY KEY, sha256 VARCHAR NOT NULL);
