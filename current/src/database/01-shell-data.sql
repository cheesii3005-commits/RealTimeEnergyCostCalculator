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
DELETE FROM tariff_plans;
DELETE FROM providers;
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

INSERT INTO providers (name, type) VALUES
('Shell Energy', 'retailer'),
('AusNet', 'network');

INSERT INTO tariff_plans (name, provider_id, region_id) VALUES
('Shell VIC Business', 1, 1),
('AusNet VIC Network', 2, 1);

INSERT INTO unit_definitions (unit, conversion_type, factor) VALUES
('c', 'static', 0.01),
('kWh', 'static', 1.0),
('day', 'static', 1.0),
('kVA', 'static', 1.0),
('Mth', 'static', 1.0),
('meter', 'static', 1.0),
('year', 'static', 1.0),
('$', 'static', 1.0);

INSERT INTO formulas (charge_type, expression) VALUES
('usage_peak', 'peak_usage * rate * loss_factor'),
('usage_offpeak', 'off_peak_usage * rate * loss_factor'),
('usage_total', 'total_usage * rate * loss_factor'),
('fixed', 'rate'),
('demand', 'max_kva * rate'),
('environment', 'total_usage * rate * loss_factor'),
('network_peak', 'peak_usage * rate * loss_factor'),
('network_offpeak', 'off_peak_usage * rate * loss_factor'),
('incentive_demand', 'incentive_kva * rate'),
('energy', 'total_usage * rate * loss_factor');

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
    name, category_id, effective_from, rate_per_unit, unit_type, charge_type, multiplier, notes, unit, region_id, loss_factor
) VALUES
('VIC_Peak', 1, '2025-01-01', 11.5511, 'usage_peak', 'usage_peak', 1.0, NULL, 'c/kWh', 1, 1.06013),
('VIC_Off_Peak', 2, '2025-01-01', 8.0880, 'usage_offpeak', 'usage_offpeak', 1.0, NULL, 'c/kWh', 1, 1.06013),
('LRECs', 3, '2025-01-01', 0.9663, 'environment', 'environment', 1.0, NULL, 'c/kWh', 1, 1.0596),
('VEECs', 4, '2025-01-01', 1.3831, 'environment', 'environment', 1.0, NULL, 'c/kWh', 1, 1.0596),
('SRECs', 5, '2025-01-01', 0.8451, 'environment', 'environment', 1.0, NULL, 'c/kWh', 1, 1.0596),
('LLVT2_Peak_Energy', 6, '2025-01-01', 4.0900, 'network_peak', 'network_peak', 1.0, NULL, 'c/kWh', 1, NULL),
('LLVT2_Off_Peak_Energy', 7, '2025-01-01', 2.9000, 'network_offpeak', 'network_offpeak', 1.0, NULL, 'c/kWh', 1, NULL),
('LLVT2_Peak_Demand', 8, '2025-01-01', 11.6000, 'demand', 'demand', 1.0, NULL, '$/kVA/Mth', 1, NULL),
('LLVT2_Summer_Incentive_Demand', 9, '2025-01-01', 8.7700, 'incentive_demand', 'incentive_demand', 1.0, NULL, '$/kVA/Mth', 1, NULL),
('AEMO_Market_Fee_Daily', 10, '2025-01-01', 2.1756, 'fixed', 'fixed', 1.0, NULL, 'c/day', 1, 1.0000),
('AEMO_Ancillary_Fee_UFE', 11, '2025-01-01', 0.0215, 'usage_total', 'usage_total', 1.0, NULL, 'c/kWh', 1, 1.0596),
('AEMO_Market_Fee', 12, '2025-01-01', 0.0394, 'usage_total', 'usage_total', 1.0, NULL, 'c/kWh', 1, 1.0596),
('Meter_Charge', 13, '2025-01-01', 2400.0000, 'fixed', 'fixed', 1.0, NULL, '$/meter/year', 1, NULL);

INSERT INTO tariff_components (
    name, category_id, effective_from, rate_per_unit, unit_type, charge_type, multiplier, notes, unit, region_id, loss_factor
) VALUES
('VIC_Peak', 1, '2023-01-01', 11.5511, 'usage_peak', 'usage_peak', 1.0, NULL, 'c/kWh', 1, 1.06013),
('VIC_Off_Peak', 2, '2023-01-01', 8.0880, 'usage_offpeak', 'usage_offpeak', 1.0, NULL, 'c/kWh', 1, 1.06013),
('LRECs', 3, '2023-01-01', 0.9663, 'environment', 'environment', 1.0, NULL, 'c/kWh', 1, 1.0596),
('VEECs', 4, '2023-01-01', 1.3831, 'environment', 'environment', 1.0, NULL, 'c/kWh', 1, 1.0596),
('SRECs', 5, '2023-01-01', 0.8451, 'environment', 'environment', 1.0, NULL, 'c/kWh', 1, 1.0596),
('LLVT2_Peak_Energy', 6, '2023-01-01', 4.0900, 'network_peak', 'network_peak', 1.0, NULL, 'c/kWh', 1, NULL),
('LLVT2_Off_Peak_Energy', 7, '2023-01-01', 2.9000, 'network_offpeak', 'network_offpeak', 1.0, NULL, 'c/kWh', 1, NULL),
('LLVT2_Peak_Demand', 8, '2023-01-01', 11.6000, 'demand', 'demand', 1.0, NULL, '$/kVA/Mth', 1, NULL),
('LLVT2_Summer_Incentive_Demand', 9, '2023-01-01', 8.7700, 'incentive_demand', 'incentive_demand', 1.0, NULL, '$/kVA/Mth', 1, NULL),
('AEMO_Market_Fee_Daily', 10, '2023-01-01', 2.1756, 'fixed', 'fixed', 1.0, NULL, 'c/day', 1, 1.0000),
('AEMO_Ancillary_Fee_UFE', 11, '2023-01-01', 0.0215, 'usage_total', 'usage_total', 1.0, NULL, 'c/kWh', 1, 1.0596),
('AEMO_Market_Fee', 12, '2023-01-01', 0.0394, 'usage_total', 'usage_total', 1.0, NULL, 'c/kWh', 1, 1.0596),
('Meter_Charge', 13, '2023-01-01', 2400.0000, 'fixed', 'fixed', 1.0, NULL, '$/meter/year', 1, NULL);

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