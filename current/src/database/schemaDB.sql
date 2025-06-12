--regions table (needs to be first as it's referenced by other tables)
CREATE TABLE regions(
    region_id SERIAL PRIMARY KEY,
    region_name TEXT,
    loss_factor DECIMAL(5,4),
    retail_peak_start INTEGER,
    retail_peak_end INTEGER,
    network_peak_hours TEXT,
    summer_months TEXT
);

--tariff categories
-- categorize tariff types such as VIC Peaks, LLV12, VEECs,
--this stores all types of charges
--'VIC_PEAK', LREC, ETC
CREATE TABLE tariff_categories(
    id SERIAL PRIMARY KEY,
    name VARCHAR NOT NULL, 
    description TEXT
);

--customer table
-- this stores the data of clients working with energy supplier
CREATE TABLE customers(
    id SERIAL PRIMARY KEY,
    company_name TEXT,
    contact TEXT,
    address TEXT,
    region_id INT REFERENCES regions(region_id)
);

--meter readings
--store real time/ periodic energy usage
--records real time/ historical data energy usage from smart meters
CREATE TABLE meter_readings (
    id SERIAL PRIMARY KEY,
    timestamp TIMESTAMP NOT NULL,
    meter_id VARCHAR,
    usage_kwh NUMERIC(10,3),
    kva  NUMERIC(10,3),
    category VARCHAR,
    zone VARCHAR,
    customer_id INT REFERENCES customers(id) -- NEW
);

CREATE TABLE providers (
    id SERIAL PRIMARY KEY,
    name TEXT NOT NULL,
    type TEXT
);

--tariff plans
CREATE TABLE tariff_plans (
    id SERIAL PRIMARY KEY,
    name TEXT NOT NULL,
    provider_id INTEGER,
    region_id INTEGER
);

--tariff components
-- holds all unit rates and changes, linked to type and zone
-- this will define how each category is calculated, unit rate, units, multipliers, date
 -- in $/kwh, kVa, or per day
--'kwh', 'kVa', 'day', etc
--(this is used for emissions or adjustments)
CREATE TABLE tariff_components(
    id SERIAL PRIMARY KEY,
    name TEXT NOT NULL,                
    category_id INTEGER REFERENCES tariff_categories(id),
    effective_from DATE,
    rate_per_unit NUMERIC(10, 6),
    unit_type VARCHAR, 
    charge_type VARCHAR,               
    multiplier NUMERIC DEFAULT 1.0,
    notes TEXT,
    unit TEXT,
    region_id INT REFERENCES regions(region_id),
    loss_factor DECIMAL(5,4),
    tariff_plan_id INTEGER REFERENCES tariff_plans(id) 
);

--tariff applicability
--defines how and when a tariff applies, for example peak/off peak timings, thresholds
-- this optionally restricts when and where the tariff would apply, this could be peak hours or zones
--example: weekdays
CREATE TABLE tariff_applicability(
    id SERIAL PRIMARY KEY,
    category_id INTEGER REFERENCES tariff_categories(id),
    zone VARCHAR,
    applicable_start TIME, 
    applicable_end TIME,
    days_applicable TEXT 
);

--cost calculations
--stores computed costs per reading or per interval
--stores result of applying the tariff to a reading(algprithm output)
CREATE TABLE cost_Calculations(
    id SERIAL PRIMARY KEY,
    reading_id INTEGER REFERENCES meter_readings(id),
    tariff_component_id INTEGER REFERENCES tariff_components(id),
    calculated_cost NUMERIC(10,2),
    calculation_timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

--market operator fees
-- this is for dailt or fixed operator fees, $/day or $/MWh
--handles AEMO daily fees and energy loss fees(UFE)
--'UFE', 'faily fee', etc etc
--example: 'kwh' or 'day'
CREATE TABLE market_op_fees(
    id SERIAL PRIMARY KEY,
    fee_type VARCHAR, 
    rate NUMERIC(10, 6),
    unit VARCHAR 
);

--meter charges
--fixed or monthly charges that are related to the meter
-- stores monthly metering fees
--monthly/per meter)
CREATE TABLE meter_charges(
    id serial PRIMARY KEY,
    charge_amount NUMERIC(10, 2),
    interval VARCHAR, 
    effective_from DATE
);

-- invoice table and invoice breakdown
CREATE TABLE invoices(
    id SERIAL PRIMARY KEY,
    customer_id INT REFERENCES customers(id),
    period_start DATE,
    period_end DATE,
    total_cost DECIMAL(12,4)
);

CREATE TABLE invoice_breakdown(
    id SERIAL PRIMARY KEY,
    invoice_id  INT REFERENCES invoices(id),
    component_id INT REFERENCES tariff_components(id),
    units_used DECIMAL(10,4),
    cost DECIMAL(10,4)
);

-- added tables for unit definitions and formulas
CREATE TABLE IF NOT EXISTS unit_definitions (
    id              SERIAL PRIMARY KEY,
    unit            VARCHAR(20) UNIQUE NOT NULL,
    conversion_type VARCHAR(20) NOT NULL,   -- e.g. 'static' or 'dynamic'
    factor          NUMERIC(12,6)   NOT NULL DEFAULT 1.0,
    factor_function VARCHAR(50)     NULL     -- e.g. 'days_in_month'
);

CREATE TABLE IF NOT EXISTS formulas (
    id          SERIAL PRIMARY KEY,
    charge_type VARCHAR(20)  UNIQUE NOT NULL,
    expression  TEXT          NOT NULL     -- e.g. "usage * rate * loss_factor"
);