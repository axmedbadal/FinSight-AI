import glob
import logging
import numpy as np
import os
import pandas as pd
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Any, Tuple

from .base_agent import TradingAgent, AgentSignal, AgentSignalType

logger = logging.getLogger(__name__)

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "data", "raw")

PAIR_MAP: Dict[str, List[str]] = {
    "SOLUSDT": ["ADAUSDT"],
    "DOTUSDT": ["ADAUSDT", "SOLUSDT"],
    "XLMUSDT": ["XRPUSDT"],
}

COINT_PVAL_HISTORY: Dict[str, List[Tuple[datetime, float]]] = {}
PAIR_DISABLED_UNTIL: Dict[str, datetime] = {}

try:
    from statsmodels.tsa.stattools import adfuller
    _HAS_STATSMODELS = True
except ImportError:
    adfuller = None
    _HAS_STATSMODELS = False


def _load_latest_csv(symbol: str, timeframe: str = "1h") -> Optional[pd.DataFrame]:
    if not os.path.isdir(DATA_DIR):
        return None
    candidates = glob.glob(os.path.join(DATA_DIR, f"*{symbol}*{timeframe}*.csv"))
    if not candidates:
        candidates = glob.glob(os.path.join(DATA_DIR, f"*{symbol}*.csv"))
    if not candidates:
        return None
    latest = max(candidates, key=os.path.getmtime)
    try:
        df = pd.read_csv(latest)
        df.columns = [c.lower() for c in df.columns]
        ts_col = next((c for c in ("timestamp", "date", "time", "open_time") if c in df.columns), None)
        if ts_col:
            df["timestamp"] = pd.to_datetime(df[ts_col])
        if "timestamp" in df.columns:
            df.set_index("timestamp", inplace=True)
        return df
    except Exception as e:
        logger.debug("Failed to load CSV %s: %s", latest, e)
        return None


def _ensure_tz_aware(series: pd.Series) -> pd.Series:
    if series.index.dtype.kind == "M":
        idx = series.index
        if hasattr(idx, "tz") and idx.tz is None:
            series = series.copy()
            series.index = idx.tz_localize("UTC")
    return series


def _ols_beta(y: np.ndarray, x: np.ndarray) -> float:
    y_mean = y.mean()
    x_mean = x.mean()
    num = ((x - x_mean) * (y - y_mean)).sum()
    denom = ((x - x_mean) ** 2).sum()
    return num / denom if denom != 0 else 0.0


def adf_test(series: np.ndarray, critical_pval: float = 0.05) -> Tuple[bool, float]:
    if not _HAS_STATSMODELS or len(series) < 10:
        return True, 0.0
    try:
        result = adfuller(series, maxlag=min(len(series) // 3, 12), autolag="AIC")
        pvalue = float(result[1])
        return pvalue < critical_pval, pvalue
    except Exception as e:
        logger.debug("ADF test failed: %s", e)
        return True, 0.0


def engle_granger_test(
    y: np.ndarray,
    x: np.ndarray,
    critical_pval: float = 0.05,
) -> Tuple[bool, float, float]:
    beta = _ols_beta(y, x)
    residuals = y - beta * x
    is_stationary, pvalue = adf_test(residuals, critical_pval)
    return is_stationary, pvalue, beta


class KalmanSpread:
    def __init__(self, vt: float = 1e-3, wt_beta: float = 1e-5, wt_alpha: float = 1e-5):
        self.vt = vt
        self.wt_beta = wt_beta
        self.wt_alpha = wt_alpha
        self.theta = np.array([0.0, 1.0], dtype=np.float64)
        self.P = np.eye(2, dtype=np.float64) * 10.0

    def update(self, y: float, x: float) -> Tuple[float, float]:
        Q = np.array([[self.wt_alpha, 0.0], [0.0, self.wt_beta]], dtype=np.float64)
        H = np.array([1.0, x], dtype=np.float64)

        self.P = self.P + Q
        e = y - H @ self.theta
        S = H @ self.P @ H.T + self.vt
        K = self.P @ H / S

        self.theta = self.theta + K * e
        self.P = (np.eye(2) - np.outer(K, H)) @ self.P

        hedge = float(self.theta[1])
        spread = float(e)
        return hedge, spread


def compute_pair_signal(
    primary_close: pd.Series,
    paired_close: pd.Series,
    window: int = 60,
    entry_z: float = 2.0,
    exit_z: float = 0.5,
    pair_key: str = "",
    coint_pval_threshold: float = 0.05,
    coint_period_days: int = 30,
    disable_break_days: int = 7,
) -> Tuple[str, float, Dict[str, Any]]:
    primary_close = _ensure_tz_aware(primary_close)
    paired_close = _ensure_tz_aware(paired_close)
    common = primary_close.dropna().align(paired_close.dropna(), join="inner")
    if common[0].empty or len(common[0]) < window:
        return "NEUTRAL", 0.0, {}

    log_p = np.log(common[0].values)
    log_q = np.log(common[1].values)
    n = len(log_p)

    is_coint = True
    coint_pval = 0.0
    if _HAS_STATSMODELS:
        is_coint, coint_pval, static_beta = engle_granger_test(
            log_p[-window:], log_q[-window:], critical_pval=coint_pval_threshold,
        )
        if not is_coint:
            static_beta = _ols_beta(log_p[-window:], log_q[-window:])
    else:
        static_beta = _ols_beta(log_p[-window:], log_q[-window:])

    kf = KalmanSpread()
    kalman_betas = []
    kalman_spreads = []
    for i in range(n):
        b, s = kf.update(log_p[i], log_q[i])
        kalman_betas.append(b)
        kalman_spreads.append(s)

    hedge_ratio = float(np.mean(kalman_betas[-window:])) if kalman_betas else 1.0
    spread_series = np.array(kalman_spreads)

    recent_spread = spread_series[-window:]
    spread_mean = float(np.mean(recent_spread))
    spread_std = float(np.std(recent_spread))
    if spread_std == 0:
        return "NEUTRAL", 0.0, {}

    z = float((spread_series[-1] - spread_mean) / spread_std)

    now = datetime.now(timezone.utc)
    if pair_key:
        if pair_key not in COINT_PVAL_HISTORY:
            COINT_PVAL_HISTORY[pair_key] = []
        COINT_PVAL_HISTORY[pair_key].append((now, coint_pval))
        cutoff = now - timedelta(days=coint_period_days)
        COINT_PVAL_HISTORY[pair_key] = [(t, p) for t, p in COINT_PVAL_HISTORY[pair_key] if t >= cutoff]
        recent_pvals = [p for _, p in COINT_PVAL_HISTORY[pair_key][-coint_period_days:]]
        rolling_coint_check = sum(1 for p in recent_pvals if p < coint_pval_threshold) >= max(len(recent_pvals) * 0.8, 1)
        lowest_coint_pval = min(recent_pvals) if recent_pvals else 1.0
    else:
        rolling_coint_check = is_coint
        lowest_coint_pval = coint_pval

    coint_break_days = 0
    if pair_key and pair_key in PAIR_DISABLED_UNTIL:
        if now < PAIR_DISABLED_UNTIL[pair_key]:
            logger.debug("Pair %s disabled until %s (cointegration broken)", pair_key, PAIR_DISABLED_UNTIL[pair_key])
            return "NEUTRAL", 0.0, {"disabled": True, "disabled_until": str(PAIR_DISABLED_UNTIL[pair_key])}

    disabled = False
    if pair_key and not rolling_coint_check and len(COINT_PVAL_HISTORY.get(pair_key, [])) >= 5:
        PAIR_DISABLED_UNTIL[pair_key] = now + timedelta(days=disable_break_days)
        disabled = True
        logger.warning("Pair %s cointegration broken — disabled for %d days", pair_key, disable_break_days)

    metadata = {
        "zscore": z,
        "hedge_ratio": hedge_ratio,
        "hedge_ratio_std": float(np.std(kalman_betas[-window:])) if kalman_betas else 0.0,
        "spread_mean": spread_mean,
        "spread_std": spread_std,
        "spread_last": float(spread_series[-1]),
        "is_cointegrated": bool(is_coint),
        "coint_pvalue": float(coint_pval),
        "coint_window_passed": rolling_coint_check,
        "kalman_beta_last": float(kalman_betas[-1]) if kalman_betas else 1.0,
        "window": n,
        "pair_disabled": disabled,
    }

    if disabled:
        return "NEUTRAL", 0.0, metadata

    if z > entry_z:
        conf = min(0.9, 0.5 + (z / 4.0))
        return "SELL", conf, metadata
    elif z < -entry_z:
        conf = min(0.9, 0.5 + (abs(z) / 4.0))
        return "BUY", conf, metadata

    return "NEUTRAL", 0.0, metadata


class PairsTradingAgent(TradingAgent):
    def __init__(
        self,
        config: Optional[Dict] = None,
        pair_map: Optional[Dict[str, List[str]]] = None,
    ):
        super().__init__(name="PairsTradingExpert", config=config)
        self.pair_map = pair_map or PAIR_MAP
        self.entry_z = 2.0
        self.exit_z = 0.5
        self.window = 60
        self.timeframe = "1h"
        self.coint_pval_threshold = 0.05
        self.coint_period_days = 30
        self.disable_break_days = 7

    def get_pairs(self, symbol: str) -> List[str]:
        return self.pair_map.get(symbol, [])

    def generate_signal(
        self,
        features_df: pd.DataFrame,
        sentiment_score: float = 0.0,
        market_regime: str = "UNKNOWN",
        ml_score: float = 0.0,
    ) -> AgentSignal:
        if features_df is None or features_df.empty:
            return AgentSignal(
                agent_name=self.name,
                symbol="UNKNOWN",
                signal_type=AgentSignalType.NEUTRAL,
                confidence=0.0,
                rationale="No features available",
                metadata={},
            )

        symbol = features_df.get("symbol", [None]).iloc[0] if "symbol" in features_df.columns else None
        if not symbol:
            symbol = "UNKNOWN"

        if "close" not in features_df.columns:
            return AgentSignal(
                agent_name=self.name,
                symbol=symbol,
                signal_type=AgentSignalType.NEUTRAL,
                confidence=0.0,
                rationale="Missing close price",
                metadata={},
            )

        if market_regime not in ("SIDEWAYS", "UNKNOWN"):
            return AgentSignal(
                agent_name=self.name,
                symbol=symbol,
                signal_type=AgentSignalType.NEUTRAL,
                confidence=0.0,
                rationale=f"Pairs trading only active in SIDEWAYS regime, got {market_regime}",
                metadata={"regime": market_regime},
            )

        pairs = self.get_pairs(symbol)
        if not pairs:
            return AgentSignal(
                agent_name=self.name,
                symbol=symbol,
                signal_type=AgentSignalType.NEUTRAL,
                confidence=0.0,
                rationale=f"No pair configured for {symbol}",
                metadata={},
            )

        primary_close = features_df["close"]
        best_signal = AgentSignalType.NEUTRAL
        best_conf = 0.0
        best_rationale = ""
        best_meta: Dict[str, Any] = {"pairs_checked": []}

        for paired_symbol in pairs:
            paired_df = _load_latest_csv(paired_symbol, self.timeframe)
            if paired_df is None or "close" not in paired_df.columns:
                best_meta["pairs_checked"].append({"pair": paired_symbol, "error": "no_data"})
                continue

            pair_key = f"{symbol}:{paired_symbol}"
            direction, confidence, meta = compute_pair_signal(
                primary_close,
                paired_df["close"],
                window=self.window,
                entry_z=self.entry_z,
                exit_z=self.exit_z,
                pair_key=pair_key,
                coint_pval_threshold=self.coint_pval_threshold,
                coint_period_days=self.coint_period_days,
                disable_break_days=self.disable_break_days,
            )
            meta["pair"] = paired_symbol
            best_meta["pairs_checked"].append(meta)

            if confidence > best_conf:
                best_conf = confidence
                if direction == "BUY":
                    best_signal = AgentSignalType.BUY
                    best_rationale = (
                        f"KF z-score {meta['zscore']:.2f} entry, "
                        f"coint p={meta['coint_pvalue']:.4f}, "
                        f"hedge={meta['hedge_ratio']:.3f}"
                    )
                elif direction == "SELL":
                    best_signal = AgentSignalType.SELL
                    best_rationale = (
                        f"KF z-score {meta['zscore']:.2f} entry, "
                        f"coint p={meta['coint_pvalue']:.4f}, "
                        f"hedge={meta['hedge_ratio']:.3f}"
                    )
                else:
                    best_signal = AgentSignalType.NEUTRAL

        if best_signal == AgentSignalType.NEUTRAL and not best_rationale:
            best_rationale = "No pair opportunity detected"

        return AgentSignal(
            agent_name=self.name,
            symbol=symbol,
            signal_type=best_signal,
            confidence=round(best_conf, 4),
            rationale=best_rationale,
            metadata=best_meta,
        )
