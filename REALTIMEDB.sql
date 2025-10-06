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
    region_ID INT REFERENCES region(region_id) ON DELETE SEET NULL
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

CREATE TABLE tariff_version(
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tariff_plan_id INT REFERENCES tariff_plans(tariff_plan_id) ON DELETE CASCADE,
    canonical_json JSONB NOT NULL,
    version INT NOT NULL DEFAULT 1,
    uploaded_by TEXT NOT NULL,
    effective_from DATE NOT NULL,
    effective_to DATE NOT NULL,
    created_at TIMESTAMP DEFAULT NOW()
);

CREATE TABLE market_operator_fees(
    fee_id SERIAL PRIMARY KEY,
    description TEXT,
    amount DECIMAL(10, 4),
    unit VARCHAR(20),
    effective_from DATE,
    effective_to DATE,
    source TEXT
);

CREATE TABLE meter_reading(
    reading_id SERIAL PRIMARY KEY,
    customer_id INT REFERNCES customer(customer_id) ON DELETE CASCADE,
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
    total_amount DECIMAL(10,2)

);

--invoice line items table 
CREATE TABLE invoice_line item(
    item_id SERIAL PRIMARY KEY,
    invoice-id INT REFERENCES invoice(invoice_id) ON DELETE CASCADE,
    component_name VARCHAR(100),
    kwh_used DECIMAL(10, 4),
    amount DECIMAL(10, 2)
);

--Calculations runs table
CREATE TABLE calculation_runs(
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tariff_versions_id UUID REFERENCES tariff_versions(id) ON DELETE CASCADE,
    customer_id INT REFERENCES customer(customer_id) ON DELTE CASCADE,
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

