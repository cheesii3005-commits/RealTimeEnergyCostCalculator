INSERT INTO regions (region_name, loss_factor)
VALUES 
('VIC', 1.0456),
('NSW', 1.0321);

INSERT INTO tariff_categories (name, description)
VALUES 
('VIC_PEAK', 'Peak rates for Victoria'),
('NSW_OFFPEAK', 'Off-peak rates for NSW');

INSERT INTO customers (company_name, contact, address, region_id)
VALUES 
('Acme Energy', 'alice@acme.com', '123 Acme St, Melbourne', 1),
('Beta Utilities', 'bob@beta.com', '456 Beta Ave, Sydney', 2);

INSERT INTO meter_readings (timestamp, meter_id, usage_kwh, kva, category, zone, customer_id)
VALUES 
(NOW(), 'MTR12345', 34.567, 10.234, 'Retail peak', 'VIC', 1),
(NOW() - INTERVAL '1 day', 'MTR67890', 12.123, 5.678, 'Off peak', 'NSW', 2);

INSERT INTO tariff_components (category_id, effective_from, rate_per_unit, unit_type, multiplier, notes, unit, region_id, loss_factor)
VALUES 
(1, '2024-01-01', 0.234567, 'kwh', 1.0, 'Standard VIC peak rate', 'kwh', 1, 1.0456),
(2, '2024-01-01', 0.123456, 'kwh', 1.0, 'Standard NSW off-peak rate', 'kwh', 2, 1.0321);

INSERT INTO tariff_applicability (category_id, zone, applicable_start, applicable_end, days_applicable)
VALUES 
(1, 'VIC', '07:00', '22:00', 'Mon-Fri'),
(2, 'NSW', '22:00', '07:00', 'All');

INSERT INTO cost_calculations (reading_id, tariff_component_id, calculated_cost)
VALUES 
(1, 1, 8.10),
(2, 2, 1.49);

INSERT INTO market_op_fees (fee_type, rate, unit)
VALUES 
('UFE', 0.001234, 'kwh'),
('Daily Fee', 0.056789, 'day');

INSERT INTO meter_charges (charge_amount, interval, effective_from)
VALUES 
(12.34, 'monthly', '2024-01-01'),
(8.75, 'monthly', '2024-01-01');

INSERT INTO invoices (customer_id, period_start, period_end, total_cost)
VALUES 
(1, '2024-05-01', '2024-05-31', 120.45),
(2, '2024-05-01', '2024-05-31', 98.76);

INSERT INTO invoice_breakdown (invoice_id, component_id, units_used, cost)
VALUES 
(1, 1, 100.2345, 23.45),
(2, 2, 80.1234, 19.87);
