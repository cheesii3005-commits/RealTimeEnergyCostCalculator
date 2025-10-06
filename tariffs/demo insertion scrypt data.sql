--demo insertion scrypt data 
-- Insert a region
INSERT INTO region (name, loss_factor) VALUES ('Victoria', 0.98);

-- Insert a customer
INSERT INTO customer (name, address, region_id)
VALUES ('Demo CustomerID', '92 Chevron Street, VIC', 1);

-- Insert a tariff plan
INSERT INTO tariff_plan (name, region_id, description)
VALUES ('Shell Energy TOU', 1, 'Time of Use Tariff Plan');

-- Insert tariff version (JSONB schema)
INSERT INTO tariff_versions (tariff_plan_id, canonical_json, version, uploaded_by, effective_from)
VALUES (
    1,
    '{
      "provider": "Shell Energy",
      "tariff_code": "SE-DOM-TOU",
      "version": "1",
      "effective_from": "2025-02-01",
      "time_bands": [
        {"id":"peak","days":["mon","tue","wed"],"times":[{"from":"15:00","to":"21:00"}]}
      ],
      "components": [
        {"id":"supply","label":"Supply Charge","unit":"c/day","rate_schedule":[{"value":95.0}],"calculation":"daily"},
        {"id":"usage_peak","label":"Peak Usage","unit":"c/kWh","rate_schedule":[{"value":38.0}],"calculation":"energy*rate"}
      ]
    }'::jsonb,
    1,
    'admin',
    '2025-02-01'
);

-- Insert meter readings
INSERT INTO meter_reading (customer_id, timestamp, kwh_used)
VALUES (1, now() - interval '1 hour', 1.25);

-- Insert calc run with demo summary
INSERT INTO calc_runs (tariff_version_id, customer_id, status, result_summary_json)
VALUES (
    1,
    1,
    'completed',
    '{"total_cost": 42.75, "breakdown": {"supply": 10.0, "peak_usage": 32.75}}'
);