# 06 — Risk Management Audit

**Date:** 2026-12-13
**Status:** **PASS** (with documented limits)

---

## 1. Verified controls

| Control | Implementation | Status |
|:--|:--|:--:|
| Position-size cap | `RiskLimits.max_position_size` | PASS |
| Portfolio exposure / concentration | `check_risk` limits | PASS |
| Correlation guard | `correlation_manager.py`, `dual_correlation_window.py` | PASS |
| Circuit breakers | `circuit_breakers.py` | PASS |
| Drawdown handling | `RiskMonitor` + risk checks | PASS |
| Fail-closed on bad inputs | New guards in `RiskManager.check_risk` | PASS |
| Rejected-signal audit trail | `_log_rejected_signal` | PASS |
| Test coverage | `test_risk_manager_failclosed.py` + existing risk tests | PASS |

## 2. Fixes applied in this pass

### RSK-F1 — `check_risk` could approve on corrupt inputs (High, fixed)
Previously a non-numeric portfolio value, a corrupt `position_size`, or a
non-finite strength could flow into sizing and produce `approved=True` with a
`NaN`/negative size. The method now **fails closed**:

- non-numeric / non-finite / `<= 0` portfolio value → reject,
  `violations=["Invalid portfolio value"]`;
- non-numeric strength → sanitised to the neutral `0.5` multiplier (strength is
  a preference, not a safety input);
- explicitly supplied but non-finite/corrupt `position_size` → reject,
  `violations=["Invalid position size"]`, logged through `_log_rejected_signal`;
- final `recommended_size` that is non-finite, zero or negative → reject.

Every rejection returns `approved=False`, `recommended_size=0.0`, `risk_score=1.0`.

- File: `risk_manager.py`
- Tests: `tests/unit/test_risk_manager_failclosed.py`
  - NaN portfolio → rejected
  - zero/negative portfolio → rejected
  - string portfolio → rejected
  - NaN position size → rejected + logged
  - non-numeric strength → neutral multiplier, still finite
  - zero/negative max position fraction → rejected

### RSK-F2 — Silent rejection visibility (Medium, fixed)
Rejected signals now go through `_log_rejected_signal` with a reason string, so
the dashboard's rejected-signal view explains *why* a trade was blocked instead
of showing an unexplained gap.

## 3. Evidence

- Targeted run: `tests/unit/test_risk_manager_failclosed.py` — all pass.
- Live run: risk integration starts cleanly; no `Error calculating portfolio
  risk` after the schema fix in report 09.
- Risk check cost remains negligible (existing benchmark: ~5 µs per signal).

## 4. Limits / open items

- Risk limits are configuration-driven; a misconfigured
  `max_position_size > 1` would still be honoured. Tracked in report 19.
- There is no exchange-side hard stop because the system is **paper-only**.
  No real-money execution exists anywhere in the codebase.
- VaR/expected-shortfall are computed in the backtester, not enforced live.

## 5. Conclusion

**PASS** for the paper-trading scope: the risk gate now fails closed on
malformed inputs, records every rejection, and is covered by regression tests.
Residual items are configuration/feature scope, not correctness defects.
