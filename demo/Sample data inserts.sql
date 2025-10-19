
--regions sample data insert
INSERT INTO region(region_name, loss_factor, network_peak_hours, summer_months)
VALUES
('North Zone' 0.0820, '{"weekday" :["18:00-21:00"], "weekend":["19:00-22:00"]}', '[6,7,8]'),
('South Zone' 0.0920, '{"weekday":["17:00-20:00"], "weekend":[]}', '[11,12,1]');

--customers sample data insert
INSERT INTO customer (name, address, region_id)
VALUES
('Darcy Johnson', '123 Main St, North City', 1),
('Bob Allen', '316 River Rd, South Town', 2),
('Charlie Smith', '987 Hilltop Ave, North City', 2);

--Tariff plans sample data insert
INSERT INTO tariff_plan (plan_name, type, region_id, provider_id, start_date, end_date)
VALUES
('Standard Residential', 'residential', 1, 101, '2025-01-01', '2025-12-31'),
('Time-of-Use Plan', 'residential', 2, 102, '2025-01-01', '2025-12-31');

--Tariff versions sample data insert
(1, '{"base_rate":0.15,"peak_rate":0.25,"offpeak_rate":0.10}', 1, 'system', '2025-01-01', '2025-06-30'),
(1, '{"base_rate":0.16,"peak_rate":0.26,"offpeak_rate":0.11}', 2, 'system', '2025-07-01', '2025-12-31'),
(2, '{"flat_rate":0.20}', 1, 'system', '2025-01-01', '2025-12-31');

--market op fees sample data insert
INSERT INTO market_op_fees (description, amount, unit, effective_from, effective_to, source)
VALUES
('Transmission Fee', 0.0050, 'per_kWh', '2025-01-01', '2025-12-31', 'Grid Operator'),
('Renewable Levy', 0.0025, 'per_kWh', '2025-01-01', '2025-12-31', 'Gov Policy');

--meter readings sample data insert
INSERT INTO meter_reading (customer_id, time_stamp, kwh_used)
VALUES
(1, '2025-09-01 18:00:00', 3.5),
(1, '2025-09-01 19:00:00', 4.2),
(2, '2025-09-01 17:00:00', 2.8),
(2, '2025-09-01 18:00:00', 3.1),
(3, '2025-09-01 20:00:00', 5.0);

--invoice sample data insert
INSERT INTO invoice (customer_id, tariff_plan_id, issue_date, due_date, total_amount)
VALUES
(1, 1, '2025-09-05', '2025-09-20', 120.50),
(2, 2, '2025-09-05', '2025-09-20', 98.75);



--invoice line sample data insert
INSERT INTO invoice_line_item (invoice_id, component_name, kwh_used, amount)
VALUES
(1, 'Energy Charge', 500.00, 100.00),
(1, 'Transmission Fee', NULL, 20.50),
(2, 'Energy Charge', 400.00, 80.00),
(2, 'Renewable Levy', NULL, 18.75);

--calculation runs sample data insert
INSERT INTO calc_runs (tariff_versions_id, customer_id, status, result_summary_json)
VALUES
((SELECT id FROM tariff_versions WHERE tariff_plan_id=1 LIMIT 1), 1, 'completed', '{"total_kwh":500,"amount":120.50}'),
((SELECT id FROM tariff_versions WHERE tariff_plan_id=2 LIMIT 1), 2, 'completed', '{"total_kwh":400,"amount":98.75}');

-- populating monthly maxes
INSERT INTO monthly_maxes (customer_id, month, max_demand_kw)
SELECT customer_id,
       date_trunc('month', reading_time)::date,
       MAX(kwh_used)
FROM meter_reading
GROUP BY customer_id, date_trunc('month', time_stamp);

