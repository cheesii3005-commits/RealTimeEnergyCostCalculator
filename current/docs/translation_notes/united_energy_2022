# United Energy Pricing Proposal 2022-23 — translation notes
Source: United Energy — Pricing Proposal (Table A1-A4)
Plan: "Residential ToU"

Row copy (from pdf table):
| Plan name | Supply c/day | Peak c/kWh | Off-peak c/kWh | Demand $/kVA/Mth | Meter $/yr | AEMO c/kWh |

Mapping:
- Supply c/day -> components: SupplyCharge (unit c/day) -> calculation: rate*days
- Peak c/kWh -> componentes: Retail_Peak_Energy (c/kWh) -> calculation: peak_usage * rate * loss_factor
- etc.

Assumptions:
- Time-band: Peak 15:00-21:00 weekdays (AEDT) -> time_bands.cover
- Loss factor: not published in A1 -> default loss_factor = 1.0 (record assumption)
- Seasonal incentive only if table shows summer months -> season: Dec 1 - Mar 31
