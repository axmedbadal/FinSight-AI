# 05 — Signal Engine Audit

**Date:** 2026-12-13
**Status:** **PARTIAL**

---

## 1. Verified behaviour

| Behaviour | Evidence | Status |
|:--|:--|:--:|
| Six-expert council voting | Live logs: per-symbol vote breakdown | PASS |
| Consensus + confidence threshold | Live logs: `Confidence 0.181 below min 0.5` | PASS |
| Rejected-signal persistence | `/api/monitoring/rejected_signals` returns 200 | PASS |
| Council state for dashboard | `/api/monitoring/council-state` returns 200 | PASS |
| Agent exception isolation | `council_v2.py`, new regression tests | PASS |
| `SignalIntegrityGate` on live path | Not used by `signal_generator` | **FAIL** |
| Stale-feature fallback labelling | Falls back to stale features on fetch failure | PARTIAL |

## 2. Fix applied in this pass

### SIG-F1 — Agent exceptions were silently downgraded to `no_signal` (fixed)
Previously, an exception inside a council agent was caught and the agent was
reported as `NEUTRAL` with reason `no_signal`, making failures indistinguishable
from genuine abstentions. Now:

```python
except Exception:
    logger.exception("Agent %s failed during council evaluation", agent_name)
    agent_signal_details[agent_name] = {
        "direction": "NEUTRAL",
        "confidence": 0.0,
        "gate_passed": False,
        "reason": "agent_error",       # distinct from no_signal
    }
    continue
```

- File: `council_v2.py`
- Tests: `tests/unit/test_council_agent_isolation.py` (exception → `agent_error`;
  abstention → `no_signal`; remaining agents still vote).
- Why it matters: silent failure attribution hid broken agents; observability
  now reflects reality.

## 3. Open findings

### SIG-F2 — Live path bypasses `SignalIntegrityGate` (High)
`council_v2.CouncilOrchestrator` wires `SignalIntegrityGate`, but
`signal_generator.py` uses its own council loop. Live signals therefore skip
multi-timeframe confirmation and gate-level integrity checks. Open; architecture
report F1.

### SIG-F3 — Stale features can still produce a signal (Medium)
When a live fetch fails, `signal_generator` logs `using stale features` and
continues. There is a 5-minute staleness guard around feature building, but the
fallback path is not hard-blocked. The log is explicit, which is good; the
signal is still emitted. This is tracked for v1.2.0 (fail-closed option).

### SIG-F4 — Confidence calibration is approximate (Low)
Council confidence is an aggregate of expert confidences, not a calibrated
probability. It is used with a `0.5` threshold. Reasonable, but not statistically
calibrated; documented in report 03.

## 4. Live evidence

From the isolated run on port 5077:
- `Council for XRPUSDT: ... consensus=SELL conf=0.18 agree=0.33`
- `Rejected signal logged for XRPUSDT: Confidence 0.181 below min 0.5`
- 4 signals generated after correlation filtering (from 4 raw).
- No uncaught exceptions in the signal path after the runtime fixes in report 07.

## 5. Conclusion

**PARTIAL.** The council is observable, fault-isolated and persists both accepted
and rejected signals. The main gap is that the newest integrity gate is not on
the live path. That is stated, not papered over.
