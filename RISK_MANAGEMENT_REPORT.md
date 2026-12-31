# Risk Management Report â€” v1.2.0

> **Status updated (2026-12-27):** This is the 2026-12-19 snapshot. Hardening commits `40df9f2`, `19e7570`, `b20d209` were pushed to `origin/v1.2.0-deps-ci-hardening`; draft PR #21 is open against `main` (`main` remains `3858115`); remote CI run `52031925650` completed **success** across all 11 jobs including Docker compose smoke. Release verdict remains **NOT READY FOR RELEASE**; see `V1_2_0_RELEASE_BLOCKER_REPORT.md` and `UPDATED_REMAINING_ISSUES.md`.

**Date:** 2026-12-19
**Branch:** `v1.2.0-engineering` (code commits `ec6c4a1..87a7829`; committed
locally, not pushed/released)
**Scope:** RISK-1, RISK-2, circuit-breaker wiring, fail-closed risk approval,
and QA-3 paper-accounting consistency.

---

## 1. Pre-trade concentration and correlation limits (RISK-1)

`RiskManager.can_open_position` now enforces the portfolio limits that were
previously only configured/reported:

- **Sector exposure** â€” existing positions with matching sector plus proposed
  notional must not exceed `max_sector_exposure Ã— equity`.
- **Geographic exposure** â€” matching `geographic_region` plus proposed notional
  must not exceed `max_geographic_exposure Ã— equity`.
- **Asset-class exposure** â€” matching `asset_class` plus proposed notional must
  not exceed `max_asset_class_exposure Ã— equity`.
- **Correlation exposure** â€” sum of positions whose correlation to the proposed
  symbol is at or above `correlation_threshold` (default 0.7) plus proposed
  notional must not exceed `max_correlation_exposure Ã— equity`.

Defaults classify USDT pairs as sector `crypto`, region `global`, asset class
`crypto`. Callers may pass explicit `sector`, `geographic_region`/`region`,
`asset_class` and `correlations`. When no correlation matrix is supplied the
gate is conservative: same-crypto positions are assumed correlated at 0.8 and
same-sector non-crypto at 0.5. Invalid/non-finite limits, positions or
correlations fail closed.

The new checks apply to opening/increasing exposure; opposite-side close
approvals remain exempt so exits are not blocked (RISK-2). The paper engine
continues to close only the held quantity (clamp preserved).

---

## 2. Circuit breaker and fail-closed orchestration

- `RiskManager` accepts an optional `circuit_breaker`. When supplied,
  `can_open_position` checks `can_trade()` and rejects new opens when halted
  or when breaker evaluation raises; halt reasons are included in the message.
- `RiskManager.record_realized_pnl(pnl, symbol)` updates daily/weekly/drawdown
  state and feeds the breaker with trade return when present.
- `main.py` constructs the breaker from `config_schema.CircuitBreakerConfig`
  when possible and passes it to `RiskManager`; initialisation failure is
  logged and the breaker remains optional.
- Removed the old `main.py` fallback that fabricated an approved mock
  `RiskCheck` when no risk manager existed. Missing risk manager now logs an
  error and refuses to execute.

---

## 3. Paper-accounting net-realized PnL (QA-3)

- Both exit paths (opposite signal and stop-loss/take-profit/max-hold) now
  persist the closing leg's realized PnL (price move minus exit commission) in
  `paper_trades.realized_pnl`; the opening leg records entry commission.
- `trade_performance.pnl_percent = realized_pnl / entry_notional` on the
  stop/take-profit/max-hold path, matching the opposite-signal path.
- Formula documented in `API.md`.
- Regression test added in `tests/unit/test_paper_accounting.py`
  (`test_stop_loss_close_records_net_realized_pnl_and_percent`).

---

## 4. Verification evidence

- `tests/unit/test_risk_gate.py` â€” concentration/correlation limits, breaker
  fail-closed, close-path exemptions and PnL state regressions (run as part of
  the suite; full suite **870 passed, 8 warnings in 382.43 s (0:06:22)**).
- `tests/unit/test_paper_accounting.py`,
  `tests/unit/test_db_recovery.py`,
  `tests/integration/test_complete_trading_pipeline.py` â€” **27 passed**
  (includes QA-3 stop-loss test).
- `tests/unit/test_live_council_v2_integration.py`,
  `tests/unit/test_security_hardening.py`, etc. verified in full suite.

---

## 5. Limits and open risk items

- Paper-only: no real-money execution, margin, borrow costs or short-locate
  availability model (RISK-3 remains open).
- Correlation defaults are heuristics when no explicit matrix is supplied.
- Circuit breaker is optional; if configuration cannot build it, risk checks
  still run without a breaker and the condition is logged.
- VaR/CVaR remain estimates, not worst-case guarantees.
- No live/broker integration or order-book/queue simulation was verified.
