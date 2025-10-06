-- ==================================
-- example queries
-- ==================================

-- getting a customer's peak consumption in september 2025:
SELECT c.name, m.month, m.max_demand_kw
FROM monthly_maxes m
JOIN customer c ON m.customer_id = c.customer_id
WHERE m.month = '2025-09-01';

--find all the customers invoices with their brakdowns
SELECT i.invoice_id, c.name, il.component_name, il.amount
FROM invoice i
JOIN customer c ON i.customer_id = c.customer_id
JOIN invoice_line_item il ON i.invoice_id = il.invoice_id;

-- tariff rules for a given plan
SELECT plan_name, version, canonical_json
FROM tariff_versions v
JOIN tariff_plan p ON v.tariff_plan_id = p.tariff_plan_id
WHERE p.plan_name = 'Standard Residential';