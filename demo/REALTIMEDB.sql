-- Finalised Real Time energy Data Database Schema (POSTGRE-JSONB)
CREATE TABLE region(
    region_id SERIAL PRIMARY KEY,
    region_name VARCHAR(100) UNIQUE NOT NULL,
    loss_factor DECIMAL(5,4),
    network_peak_hours JSONB,
    summer_months JSONB
);

--region_id= auto incremented primary key
-- region_name is unique, this ensures no duplication of names
-- loss factors with 4 decimal presicion to account for transmission or distribution issues
-- network peak hours JSONB to store flexible peak hours
-- summer_months to define seasonal rules (example: [4,5,6,7,8] for april through to august)
-- JSONB allows for structured data within variables instead of rigid columns

CREATE TABLE customer(
    customer_id SERIAL PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    address TEXT,
    region_ID INT REFERENCES region(region_id) ON DELETE SET NULL
);

CREATE TABLE tariff_plan(
    tariff_plan_id SERIAL PRIMARY KEY,
    plan_name VARCHAR(100) NOT NULL,
    type VARCHAR(50) NOT NULL,
    region_id INT REFERENCES region(region_id) ON DELETE CASCADE,
    provider_id INT,
    start_date DATE,
    end_date DATE
);

--=======================
--Tariff Versions table
--=======================
CREATE EXTENSION IF NOT EXISTS pgcrypto

CREATE TABLE tariff_version(
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tariff_plan_id INT REFERENCES tariff_plan(tariff_plan_id) ON DELETE CASCADE,
    canonical_json JSONB NOT NULL, --example base_rate: 0.15, "peak rate":
    version INT NOT NULL DEFAULT 1,
    uploaded_by TEXT NOT NULL,
    effective_from DATE NOT NULL,
    effective_to DATE NOT NULL,
    created_at TIMESTAMP DEFAULT NOW()
);

-- MARKET OPERATOR FEES TABLE
CREATE TABLE market_operator_fees(
    fee_id SERIAL PRIMARY KEY,
    description TEXT,
    amount DECIMAL(10, 4),
    unit VARCHAR(20),            -- example: :kwh", "flat"
    effective_from DATE,
    effective_to DATE,
    source TEXT
);

CREATE TABLE meter_reading(
    reading_id SERIAL PRIMARY KEY,
    customer_id INT REFERENCES customer(customer_id) ON DELETE CASCADE,
    time_stamp TIMESTAMP NOT NULL,
    kwh_used DECIMAL(10,4) NOT NULL

);

--invoices table
CREATE TABLE invoice (
    invoice_id SERIAL PRIMARY KEY,
    customer_id INT REFERENCES customer(customer_id) ON DELETE CASCADE,
    tarff_plan_id INT REFERENCES tariff_plan(tariff_plan_id) ON DELETE SET NULL,
    issue_date DATE,
    due_date DATE,
    total_amount DECIMAL(10,2),
    billing_period_start DATE,
    billing_period_end DATE

);

--invoice line items table 
CREATE TABLE invoice_line_item(
    item_id SERIAL PRIMARY KEY,
    invoice_id INT REFERENCES invoice(invoice_id) ON DELETE CASCADE,
    component_name VARCHAR(100),
    kwh_used DECIMAL(10, 4),
    amount DECIMAL(10, 2)
);

--Calculations runs table
CREATE TABLE calculation_runs(
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tariff_versions_id UUID REFERENCES tariff_version(id) ON DELETE CASCADE,
    customer_id INT REFERENCES customer(customer_id) ON DELETE CASCADE,
    started_at TIMESTAMP DEFAULT NOW(),
    finished_at TIMESTAMP,
    status TEXT CHECK (status IN ('pending', 'running', 'completed', 'failed')) DEFAULT 'pending',
    result_summary_json JSONB
);

--Create monthly maximum demand for recognising trend
CREATE TABLE monthly_maxes(
    id SERIAL PRIMARY KEY,
    customer_id INT REFERENCES customer(customer_id) ON DELETE CASCADE,
    month DATE NOT NULL,
    max_demand_kw NUMERIC(10, 4) not null,
    created_at TIMESTAMP DEFAULT NOW()
);

--=======================================
-- Populate monthly maxes from readings:
--=======================================

INSERT INTO monthly_maxes(customer_id, month, max_demand_kw)
SELECT
       customer_id,
       date_trunc('month' reading_time):: date AS month,
       MAX(kwh_used) AS max_demand_kw
FROM meter_reading
GROUP BY customer_id, date_trunc('month', reading_time);

--=======================================
-- Performance indexes:
--=======================================
-- Indexes in POSTGRESQL work like a lookup table, hence without indexes,
-- POSTGRE has to scan the entire table sequentially (sequential scans)
-- to find matching rows. Using indexes allows for direct jumping to 
-- matching records, improving time efficiency and I/O
-- In this case, we add 4 strategic indexes on tables that will be heavily queried--
-- > Meter Readings for time series data
-- > Tariff Versions for JSONB configurations GIN indexes
-- > Calculation runs for job tracking
-- > Monthly Demand Queries for analytics
--=======================================
--Meter Readings
-- > meter_reading will liekly contain millions of rows, with most queries filtered by customers and a time window
-- > by introducing this composite index cust_id + read_time, makes lookups faster
CREATE INDEX IF NOT EXISTS ix_meter_readings_customer_time
  ON meter_reading(customer_id, reading_time DESC);

--recent data focus
-- > for dashboards and real time reports in which mostly query recent readings like current year or month
-- > WHERE clause makes it a partial index, faster search
CREATE INDEX IF NOT EXISTS ix_meter_readings_recent
  ON meter_reading(reading_time)
  WHERE reading_timr > date_trunc('year', now());

--Tariff Versions JSONB
-- > tariff_versions. canonical json stores tariff rates
-- > like base, peak, off peak as JSONB. hence without a GIN
-- >  generalized inverted index, POSTGRESQL has to parse every JSON field in the table which will take up too much time
-- >  With GIN, JSON keys and values are indexed and queries or key existence such as '@', '?' etc become near instant
CREATE INDEX IF NOT EXISTS ix_tariff_versions_json_gin
  ON tariff_versions USING GIN(canonical_json jsonb_path_ops);
  
--Region JSONB fields
-- > GIN index makes JSON lookups extremely fast
CREATE INDEX IF NOT EXISTS ix_region_peak_hours_gin
  ON region USING GIN(network_peak_hours jsonb_path_ops);

-- Invoice queries
-- > invoices are frequently retrieved per customer for a given billing cycle
-- >  the composite index supports queries as such and allows POSTGRE sql to perform a range scan
-- >  instead of every single invoice
CREATE INDEX IF NOT EXISTS ix_invoice_customer_period
  ON invoice(customer_id, billing_period_start, billing_period_end);


-- Calculation runs
-- > this index ensures POSTGRE SQL can instantly filter on status instead of scanning the entire table sequentially
CREATE INDEX IF NOT EXISTS ix_invoice_customer_period
  ON calc_runs(status);

--Monthy maxes
-- > supports monthly analytics and trend recognition queries
CREATE INDEX IF NOT EXISTS ix_monthly_customer_month
  ON monthly_maxes(customer_id, month);


