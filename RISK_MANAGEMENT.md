# Risk Management

The risk engine is the most safety-critical part of FinSight AI. It is
**fail-closed**: when a required check cannot be evaluated, the trade is
rejected rather than allowed.

## Where it lives

| Module | Responsibility |
|:--|:--|
| `risk_manager.py` | Sizing, VaR/CVaR, exposure, stops, drawdown, risk decisions |
| `circuit_breakers.py` | Daily loss, consecutive losses, trailing win-rate, ATR spike halts |
| `correlation_manager.py` | Correlated exposure between pairs |
| `portfolio_optimizer.py` | Markowitz efficient frontier (advisory only) |

## `RiskManager.check_risk()`

```python
check = risk_manager.check_risk(signals, portfolio_value, positions)
check.approved             # bool
check.recommended_size     # notional
check.risk_score           # 0..1
check.rejection_reasons    # list[str]
```

Every accepted or rejected signal is logged with a reason, and rejected signals
are persisted for the dashboard's Forensics view. A rejection is a normal,
auditable outcome — not an exception.

## Sizing

`PositionSizer` supports:

- **Fractional Kelly** (`kelly_criterion`) — defaults to a conservative
  fraction. Probabilities and payoffs are estimates, not certainties; never
  pass a Kelly fraction of 1.0.
- **Fixed fractional** — risk a fixed fraction of equity per trade.
- **Volatility-adjusted** — target risk divided by ATR/volatility.
- **Risk parity** — inverse-volatility allocation across assets.

`config.json` sets `risk_management.kelly_fraction = 0.5` and
`max_risk_per_trade_pct = 0.02`.

## Hard limits (`RiskLimits`)

| Limit | Default |
|:--|:--:|
| Max position size | 5% of portfolio |
| Max sector exposure | 25% |
| Max geographic exposure | 40% |
| Max asset-class exposure | 60% |
| Max correlated exposure | 30% |
| Max daily loss | 2% |
| Max weekly loss | 5% |
| Max drawdown | 15% |
| VaR confidence | 95% |
| Expected-shortfall confidence | 95% |

These are code defaults. `config.json` adds stricter/looser values for some
fields; the effective limit is the lower of the two where both apply.

## Market risk measures

- Historical VaR and parametric VaR
- Expected shortfall (CVaR)
- Tail-risk measurement across confidence levels
- Stress scenarios (`perform_stress_testing`)
- Portfolio concentration and correlation risk

## Stops and exits

`StopLossManager` provides trailing stops, volatility-based (ATR) stops, time
stops and risk/reward profit targets. `DynamicExitConfig` in `config.json`
controls activation distance and trailing distance.

## Circuit breakers

`circuit_breakers.CircuitBreaker` blocks new trades when any breaker is active:

| Breaker | Default trigger | Resume |
|:--|:--|:--|
| Daily loss | 3% in a day | Next day |
| Consecutive losses | 5 in a row | 4 hours |
| Trailing win rate | Below threshold | 48 hours |
| ATR spike | 2σ volatility spike | 2 hours |

`can_trade()` returns `False` while halted. Halts are explicit and queryable via
`get_halt_reasons()` / `get_status_summary()`.

## Fail-closed guarantees

- Missing or stale prices cannot produce a fresh signal (checked in the
  integrity gate and risk engine).
- Duplicate positions are blocked.
- Insufficient capital rejects the order.
- Exceptions inside the gate or risk engine reject, not approve.
- Risk controls are never silently disabled; changing them requires a config
  change and is visible in the diff.

## What is not guaranteed

- VaR/CVaR are statistical estimates, not worst-case bounds.
- Kelly sizing assumes the estimated edge is real; it rarely is exactly.
- Circuit breakers reduce damage but cannot prevent gap risk.
- Paper trading has no market impact and therefore underestimates slippage.

Treat all risk parameters as research inputs and re-validate them on your own
data.
