# Shell / United distribution area — translation notes (composite canonical)

## 1) Source & scope
- Source: published Shell price list excerpt for United distribution area (small business lines) — values transcribed from the content you provided.
- Scope: small-business published products in the excerpt. This canonical *does not* include AEMO, environmental schemes (LREC/VEEC/SREC) or distributor appendix pass-through lines unless explicitly published in the excerpt. Use fallback injection to include external pass-throughs if required for full-cost view.

## 2) File design & core idea
- Single canonical JSON contains:
  - A **base** (Single Rate) with base supply and retail all-times components.
  - A `meta.variants` object that documents plan variants (TOU, TOD, demand products, controlled-load).
  - A `time_bands` array with reusable band IDs.
  - A `components` array containing all published component primitives (retail bands, controlled load, demand items).
- Variant behaviour: the engine / pre-processor merges variant overrides on top of base.
  - Example: selecting `TOD` variant means use `time_bands` for TOD and use components that apply to `usage_peak/shoulder/offpeak` as supplied in canonical.
  - Implementation choice: variants are *metadata* here; merging logic is the responsibility of the loader (see section 6).

## 3) How components map to invoice semantics
- `applies_to` tokens:
  - `usage_total`: single-rate / anytime usage
  - `usage_peak`, `usage_shoulder`, `usage_offpeak`, `usage_controlled`: map to labelled meter buckets (engine computes these from 30-min buckets with `time_bands`)
  - `demand`: demand components (monthly max within demand window)
  - `fixed`: supply / meter / day-based charges
- `calculation` strings are simple math expressions using these variables: `total_usage`, `peak_usage`, `off_peak_usage`, `usage_shoulder`, `usage_controlled`, `max_kw`, `max_kva`, `rate`, `loss_factor`, `days`.

## 4) Demand units & conversion
- Published demand rates are given as `c/kW/day`. To evaluate in a billing period:
  - Convert `c` → $: multiply by 0.01.
  - `c/kW/day` → to dollars for billing period: `($ per kW per day) * days_in_period`
  - Calculation uses `max_kw * rate` where `rate` is what `convert_rate_value()` returns for the billing period.
- Engine notes:
  - `convert_rate_value(rate_value, unit_str, period_start, period_end)` should parse `c/kW/day` and return $/kW for the billing period (it currently multiples by `days` if denominator contains `day`).
  - Ensure engine exposes `max_kw` (derived from meter `kw` column if present) and `max_kva` if meters report kva. If only `kva` present and demand published per kW, implement `approx_kw = kva * pf` or have a mapping policy.

## 5) Controlled load (conditional component)
- `UNE_Controlled_Load` included in canonical; apply only when meter data contains a separate controlled-load meter stream (role/flag) OR the plan variant is `SingleRate_Controlled`.
- Implementation options:
  1. Keep component in tariff and skip evaluation if `usage_controlled == 0` — engine logs `skipped: no_controlled_meter`.
  2. Variant-based: only merge controlled-load component into active plan when variant selected.
- Frontend UX: present a checkbox "has dedicated controlled circuit / hot water meter" when the user selects the plan; otherwise engine will detect from meter CSV.

## 6) Variant merge strategy (recommended)
- Loader algorithm to turn canonical+variant into runtime tariff:
  1. Start from base canonical.
  2. If caller specifies a variant (e.g., `TOD`), merge variant `time_bands` over base `time_bands` (add/replace IDs).
  3. For variant `overrides.components` (if present), for each override:
     - If component `id` exists in base components: replace that component object (full replace) or only apply explicit fields (choice: full replace simpler & auditable).
     - If id not present: append as new component.
  4. The result is the runtime tariff JSON that the engine validates and executes.
- Note: my canonical keeps all component primitives present so a merge may simply activate the right `time_bands` and engine will evaluate those components whose `applies_to` buckets are non-zero.

## 7) Missing/External items
- The publication excerpt does not show:
  - AEMO market fees or ancillary fees (often published elsewhere or itemised in invoices).
  - Environmental schemes (LRECs, VEECs, SRECs).
  - Distributor-specific DUoS detailed line items (some retailers bundle these into the retail rate).
- Options:
  - **Leave out** (preferred for faithful reproduction of customer-facing retail price list).
  - **Inject fallbacks** at evaluation time using `meta.fallback_rates` or a central `tests/fixtures/default_rates.json` (useful for full-cost comparisons).
  - **Fetch distributor appendix** (Appendix A) from distributor publication — better approach for accurate distributor lines.
- I recommend using fallback injection for testing/demos, and fetching distributor Appendix (United Energy Appendix A) for production-grade invoices.

## 8) Differences vs Origin (approach & reasoning)
- Origin: simpler price list (supply + retail usage). We represented Origin as a single file with variants like `TwoPeriod_TOU` and included clear overrides. The engine evaluation used those bands only.
- Shell (United area) composite: more complex because publication contains both retail-only products and demand-oriented products and multiple TOD variants. Implementation follows the same approach as Origin:
  - One canonical file, variant metadata, and full component primitives inside components array.
  - **Difference**: Shell file keeps more demand items and many published variants — therefore merging / activation logic must handle demand rolling windows and min demand rules (e.g., 1.5 kW min).
- Practically speaking, use the **same loader & merge approach** for both Origin and Shell; Shell has additional components that may be unused unless variant/demand conditions met.

## 9) How the engine should evaluate this file
1. Caller chooses tariff + variant (e.g., `SHELL-UNE-COMPOSITE-2022`, variant `TOD9`).
2. Loader merges variant into the base canonical to produce runtime tariff (time_bands & components).
3. Engine reads meter CSV(s), resamples to 30-min buckets, localises to `time_zones`.
4. Engine computes `usage_total`, `usage_peak`, `usage_shoulder`, `usage_offpeak`, and `usage_controlled` (if multiple meter streams).
5. Engine computes demand aggregates (`max_kw` or `max_kva`) using `rolling_window` rules for demand components where applicable.
6. Engine converts published rate units to $ appropriate for billing period (convert_rate_value).
7. Engine evaluates `calculation` expressions (safe AST evaluator).
8. If a required published component is missing (e.g., AEMO), the loader may inject a fallback component if `meta.fallback_rates` provided.
9. Produce invoice lines, annotate provenance (published vs injected fallback vs invoice-override).

## 10) Notes & TODOs for accuracy
- Confirm whether demand measurements are `kW` or `kVA` for the customer class; canonical uses `kW` because publication shows `c/kW/day`. If the meter only reports `kVA`, do one of:
  - Use `max_kva` and treat as `max_kw` if PF known/assumed.
  - Prefer distributor note / meter config telling which to use.
- If distributor-level DUoS lines needed, get the distributor Appendix (United Energy Appendix A lines) and add them (with `category: network_energy`)
- For testing/demos: use fallback injection for AEMO and environmental charges so invoices look like Shell invoices.

