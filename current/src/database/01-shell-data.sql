-- 01-shell-data.sql
-- Resets and inserts Shell Tariff configuration for customer calculations (DEV ONLY)

-- Cleanup
DELETE FROM invoice_breakdown;
DELETE FROM invoices;
DELETE FROM cost_calculations;
DELETE FROM meter_readings;
DELETE FROM tariff_applicability;
DELETE FROM tariff_components;
DELETE FROM tariff_categories;
DELETE FROM customers;
DELETE FROM market_op_fees;
DELETE FROM meter_charges;
DELETE FROM regions;

-- 1. Insert region
INSERT INTO regions (region_name, loss_factor)
VALUES ('VIC', 1.06013);

-- 2. Insert customer
INSERT INTO customers (company_name, contact, address, region_id)
VALUES 
('Test Energy', 'test@test.com', '123 Test St, Melbourne', 1);

-- 2. Insert tariff categories
INSERT INTO tariff_categories (name, description) VALUES
('VIC_Peak', 'Peak rates for Victoria'),
('VIC_Off_Peak', 'Off-peak rates for Victoria'),
('LRECs', 'Large-scale Renewable Energy Certificates'),
('VEECs', 'Victorian Energy Efficiency Certificates'),
('SRECs', 'Small-scale Renewable Energy Certificates'),
('LLVT2_Peak_Energy', 'Network Peak Energy'),
('LLVT2_Off_Peak_Energy', 'Network Off-Peak Energy'),
('LLVT2_Peak_Demand', 'Network Peak Demand Charge'),
('LLVT2_Summer_Incentive_Demand', 'Summer Incentive Demand'),
('AEMO_Market_Fee', 'Market Operator Fee'),
('AEMO_Ancillary_Fee_UFE', 'Unaccounted for Energy Fee'),
('AEMO_Market_Fee_Daily', 'Daily Market Operator Fee'),
('Meter_Charge', 'Annual Meter Charge');

-- 3. Insert tariff components (map CSV rows)
INSERT INTO tariff_components (
    category_id, effective_from, rate_per_unit, unit_type, multiplier, notes, unit, region_id, loss_factor
) VALUES
(1, '2025-01-01', 11.5511, 'energy', 1.0, NULL, 'c/kWh', 1, 1.06013),
(2, '2025-01-01', 8.0880, 'energy', 1.0, NULL, 'c/kWh', 1, 1.06013),
(3, '2025-01-01', 0.9663, 'environment', 1.0, NULL, 'c/kWh', 1, 1.0596),
(4, '2025-01-01', 1.3831, 'environment', 1.0, NULL, 'c/kWh', 1, 1.0596),
(5, '2025-01-01', 0.8451, 'environment', 1.0, NULL, 'c/kWh', 1, 1.0596),
(6, '2025-01-01', 4.0900, 'network', 1.0, NULL, 'c/kWh', 1, NULL),
(7, '2025-01-01', 2.9000, 'network', 1.0, NULL, 'c/kWh', 1, NULL),
(8, '2025-01-01', 11.6000, 'demand', 1.0, NULL, '$/kVA/Mth', 1, NULL),
(9, '2025-01-01', 8.7700, 'demand', 1.0, NULL, '$/kVA/Mth', 1, NULL),
(10, '2025-01-01', 2.1756, 'fixed', 1.0, NULL, 'c/day', 1, 1.0000),
(11, '2025-01-01', 0.0215, 'usage', 1.0, NULL, 'c/kWh', 1, 1.0596),
(12, '2025-01-01', 0.0394, 'usage', 1.0, NULL, 'c/kWh', 1, 1.0596),
(13, '2025-01-01', 2400.0000, 'fixed', 1.0, NULL, '$/meter/year', 1, NULL);

-- 4. Insert dummy tariff applicability (can be extended)
INSERT INTO tariff_applicability (category_id, zone, applicable_start, applicable_end, days_applicable) VALUES
(1, 'VIC', '07:00', '19:00', 'Mon-Fri'),
(2, 'VIC', '19:00', '07:00', 'All');

-- 5. Market Operator Fees
INSERT INTO market_op_fees (fee_type, rate, unit) VALUES
('UFE', 0.001234, 'kWh'),
('Daily Fee', 0.056789, 'day');

-- 6. Meter Charge
INSERT INTO meter_charges (charge_amount, interval, effective_from) VALUES
(2400.00, 'year', '2025-01-01');

-- 7. Insert dummy invoice
INSERT INTO invoices (customer_id, period_start, period_end, total_cost) VALUES
(1, '2025-01-01', '2025-01-31', 517.84);

-- 8. Insert dummy invoice breakdown
-- Insert invoice breakdowns
INSERT INTO invoice_breakdown (invoice_id, component_id, units_used, cost)
VALUES 
    (1, 1, 120.00, ROUND(120.00 * 11.5511 / 100, 4)), -- VIC_Peak
    (1, 2, 80.00,  ROUND(80.00 * 8.088 / 100, 4)),    -- VIC_Off_Peak
    (1, 3, 200.00, ROUND(200.00 * 0.9663 / 100, 4)),  -- LRECs
    (1, 4, 200.00, ROUND(200.00 * 1.3831 / 100, 4)),  -- VEECs
    (1, 5, 200.00, ROUND(200.00 * 0.8451 / 100, 4)),  -- SRECs
    (1, 6, 120.00, ROUND(120.00 * 4.09 / 100, 4)),    -- LLVT2_Peak_Energy
    (1, 7, 80.00,  ROUND(80.00 * 2.9 / 100, 4)),      -- LLVT2_Off_Peak_Energy
    (1, 8, 30.00,  ROUND(30.00 * 11.6, 4)),           -- LLVT2_Peak_Demand ($/kVA)
    (1, 9, 15.00,  ROUND(15.00 * 8.77, 4)),           -- LLVT2_Summer_Incentive_Demand
    (1, 10, 200.00, ROUND(200.00 * 2.1756 / 100, 4)); -- AEMO_Market_Fee