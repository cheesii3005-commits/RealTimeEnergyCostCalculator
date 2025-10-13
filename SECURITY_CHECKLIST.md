# Energy Billing System – Safe Evaluation Security Checklist & Sign-Off

**Project:** Energy Billing System (API & CLI)  
**Module:** utils/safe_eval.py  
**Date:** 2025-10-05

---

## 1. Safe Formula Evaluation

- All tariff formulas are evaluated exclusively using `safe_eval`.
- No use of Python `eval` or `exec` anywhere in the system.
- Only numeric operations, comparisons, boolean logic, and ternary expressions are allowed.
- A small, strictly audited whitelist of pure functions is supported: `abs`, `min`, `max`, `round`, `ceil`, `floor`, `sqrt`.
- **Update:** Integration with the billing engine ensures all formulas from API or config go through `safe_eval` automatically.

---

## 2. AST Node Restrictions

- Attribute access, subscripting, comprehensions, f-strings, lambdas, assignments, imports, and dunder access are all explicitly forbidden.
- Unexpected AST nodes automatically raise `UnsafeExpression`.
- Exceeds depth limits or excessively large numbers trigger safety exceptions to prevent DoS attacks.
- **Update:** The `_Evaluator` class enforces these rules consistently. Extensive test coverage ensures no bypasses.

---

## 3. Function Call Limits

- Only whitelisted functions can be called.
- Function calls must be direct names; no chained calls, no dynamic or lambda functions.
- Keyword arguments are validated numerically; all inputs are sanitized to prevent code execution.

---

## 4. Number & Exponent Guards

- Maximum numeric literal: 10^12.
- Maximum exponent for `**` operator: 10.
- Booleans are not allowed as numeric inputs.
- Any violation raises `UnsafeExpression`.
- **Update:** All formulas from API are tested against these limits, and numeric bounds are enforced.

---

## 5. Fuzzing & Malicious Input Testing

- Hypothesis-based fuzz tests simulate random expressions to verify `safe_eval` rejects unsafe constructs.
- Integration tests run real formulas from the API to ensure they cannot bypass `safe_eval`.
- Known attack patterns such as `__import__`, `().__class__`, `lambda`, f-strings, or generator expressions are blocked.

---

## 6. Integration Test & Logging

- Integration tests fetch data from API (`/customers`, `/meter_readings`, `/formulas`, `/tariff_components`) and process it through the billing engine.
- Charges, variables, and intermediate formula results are logged for auditing.
- Optional POST to API verified for correctness.
- Manual inputs for network peak usage (`input()`) are overridden in automated tests using `monkeypatch` to prevent blocking CI pipelines.  
- Integration test dates are aligned with seeded data (`2025-01-01` to `2025-01-31`) to ensure invoice calculations return valid results.  
- Customer selection defaults to the demo customer (`Demo Customer`) or `id=1` if API is empty, making tests more robust.  

**Integration Test Setup Note**  

- Automated tests require at least one customer in the API.  
- If `/customers` is empty, `test_energy_billing_integration` and `test_invoice_post_to_api` will fail.  

 **Solutions:**
  - Seed the API with a test customer before running tests (`seed_revised.py`).  
  - Or mock the API responses in CI to provide a dummy customer. 
- This does **not affect safe_eval security or production code**.

---

## 7. Updates & Improvements

- Removed YAML/config file dependency for formulas; all formulas now come from API, ensuring a single source of truth.
- All unit conversions are validated, and missing units trigger warnings to prevent silent failures.
- Exception handling in formula evaluation logs warnings for non-critical errors but ensures integration tests fail on critical formula misconfigurations.

---

## 8. Sign-Off

After extensive testing, review, and validation, we confirm:

- The `safe_eval` module is fully integrated and restricts all unsafe Python constructs.
- All real-world tariff formulas from the API are safely evaluated.
- The system logs all critical information for auditing purposes.
- Integration tests confirm correct numeric outputs and overall end-to-end functionality.

**Result:** Safe evaluation is approved for demo and production use, with no known bypasses or security vulnerabilities in formula evaluation.

**Signed Off By:** Madara Hewa Duwage

**Date:** 2025-10-13



