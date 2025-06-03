-- Insert test regions
INSERT INTO regions (region_name, loss_factor) VALUES
('VIC', 1.1),
('NSW', 1.05);

-- Insert test customers
INSERT INTO customers (company_name, contact, address, region_id) VALUES
('Test Company', 'John Doe', '123 Test St', 1);

-- Insert test tariff categories
INSERT INTO tariff_categories (name, description) VALUES
('PEAK', 'Peak hour energy charges'),
('OFF_PEAK', 'Off-peak hour energy charges');

-- Insert test tariff components
INSERT INTO tariff_components (
    category_id, 
    effective_from, 
    rate_per_unit, 
    unit_type, 
    unit, 
    region, 
    loss_factor,
    multiplier,
    notes
) VALUES
(1, '2024-01-01', 0.15, 'energy', 'kWh', 1, 1.1, 1.0, 'Peak rate for VIC'),
(2, '2024-01-01', 0.10, 'energy', 'kWh', 1, 1.1, 1.0, 'Off-peak rate for VIC');

-- Insert test tariff applicability
INSERT INTO tariff_applicability (
    category_id, 
    zone, 
    applicable_start, 
    applicable_end, 
    days_applicable
) VALUES
(1, 'VIC', '08:00:00', '22:00:00', 'weekdays'),
(2, 'VIC', '22:00:00', '08:00:00', 'weekdays');

-- Insert test meter readings
INSERT INTO meter_readings (
    timestamp, 
    meter_id, 
    usage_kwh, 
    kva, 
    category, 
    zone
) VALUES
('2024-01-01 10:00:00', 'METER001', 100.0, 50.0, 'PEAK', 'VIC'),
('2024-01-01 23:00:00', 'METER001', 50.0, 25.0, 'OFF_PEAK', 'VIC');

-- Insert test market operator fees
INSERT INTO market_op_fees (fee_type, rate, unit) VALUES
('UFE', 0.001, 'kWh'),
('Daily Fee', 10.00, 'day');

-- Insert test meter charges
INSERT INTO meter_charges (charge_amount, interval, effective_from) VALUES
(25.00, 'monthly', '2024-01-01');

-- Insert test cost calculations
INSERT INTO cost_calculations (
    reading_id,
    tariff_component_id,
    calculated_cost,
    calculation_timestamp
) VALUES
(1, 1, 15.00, '2024-01-01 10:00:00'),
(2, 2, 5.00, '2024-01-01 23:00:00');

-- Insert test invoices
INSERT INTO invoices (
    id,
    customer_id,
    period_start,
    period_end,
    total_cost
) VALUES
(1, 1, '2024-01-01', '2024-01-31', 20.00);

-- Insert test invoice breakdown
INSERT INTO invoice_breakdown (
    invoice_id,
    component_id,
    units_used,
    cost
) VALUES
(1, 1, 100.0, 15.00),
(1, 2, 50.0, 5.00); 