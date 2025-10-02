Source: Origin Basic -- Victoria price sheets (Aug 2024 United Energy distributor)
Extracted Items: supply charge, energy rates for three product: single-rate (Anytime), PeakPlus with dedicated off-peak circuit, two-period TOU (peak 1500-2100 all days). Converted c to $ inside engine\
Time band mapping:
- Two period TOU peak window = 1500-2100 (Origin doc states this explicitly). Map tariff `time_bands` accordingly
Missing and or external items:
- AEMO fees not listed on sheet, fetch from AEMO or previous invoice samples
- Environmental cert costs: obtain from state scheme announcements or retailer disclosures
- Metering charges or pass-through fees: Origin includes meter fees table separately, map if meter charge line to be included
Controlled or Dedicated circuits: treat controlled load as separate `applies_to` (`usage_controlled`) and expect dedicated meter reading, if not present treat as part of main meter and document the assumption