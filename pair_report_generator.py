"""
Per-Pair Backtest Report Generator.

Produces structured per-pair and aggregated performance reports from
multi-symbol backtest results. Outputs JSON and optional HTML.
"""

import json
import logging
import os
from dataclasses import dataclass, asdict
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

logger = logging.getLogger(__name__)


@dataclass
class PairMetrics:
    symbol: str
    total_return: float
    annualized_return: float
    volatility: float
    sharpe_ratio: float
    sortino_ratio: float
    max_drawdown: float
    win_rate: float
    profit_factor: float
    total_trades: int
    avg_profit_per_trade: float
    avg_holding_period: float


def compute_pair_metrics(
    symbol: str,
    perf_metrics: Any,
    trades_df: Any,
) -> PairMetrics:
    total_return = getattr(perf_metrics, "total_return", 0.0)
    annualized_return = getattr(perf_metrics, "annualized_return", 0.0)
    volatility = getattr(perf_metrics, "volatility", 0.0)
    sharpe_ratio = getattr(perf_metrics, "sharpe_ratio", 0.0)
    sortino_ratio = getattr(perf_metrics, "sortino_ratio", 0.0)
    max_drawdown = getattr(perf_metrics, "max_drawdown", 0.0)
    win_rate = getattr(perf_metrics, "win_rate", 0.0)
    profit_factor = getattr(perf_metrics, "profit_factor", 0.0)

    total_trades = 0
    avg_profit_per_trade = 0.0
    avg_holding_period = 0.0

    if trades_df is not None and not trades_df.empty:
        close_trades = trades_df[trades_df["type"].isin(["SELL", "BUY_TO_COVER"])]
        total_trades = len(close_trades)
        if total_trades > 0 and "pnl" in close_trades.columns:
            avg_profit_per_trade = float(close_trades["pnl"].mean())
        if total_trades > 0 and "holding_period" in close_trades.columns:
            avg_holding_period = float(close_trades["holding_period"].mean())

    return PairMetrics(
        symbol=symbol,
        total_return=float(total_return) if not isinstance(total_return, (int, float)) else float(total_return),
        annualized_return=float(annualized_return) if not isinstance(annualized_return, (int, float)) else float(annualized_return),
        volatility=float(volatility) if not isinstance(volatility, (int, float)) else float(volatility),
        sharpe_ratio=float(sharpe_ratio) if not isinstance(sharpe_ratio, (int, float)) else float(sharpe_ratio),
        sortino_ratio=float(sortino_ratio) if not isinstance(sortino_ratio, (int, float)) else float(sortino_ratio),
        max_drawdown=float(max_drawdown) if not isinstance(max_drawdown, (int, float)) else float(max_drawdown),
        win_rate=float(win_rate) if not isinstance(win_rate, (int, float)) else float(win_rate),
        profit_factor=float(profit_factor) if not isinstance(profit_factor, (int, float)) else float(profit_factor),
        total_trades=total_trades,
        avg_profit_per_trade=avg_profit_per_trade,
        avg_holding_period=avg_holding_period,
    )


@dataclass
class AggregatedMetrics:
    total_return_mean: float
    sharpe_mean: float
    win_rate_mean: float
    max_drawdown_worst: float
    best_pair: str
    worst_pair: str


def aggregate_pair_metrics(pair_list: List[PairMetrics]) -> AggregatedMetrics:
    if not pair_list:
        return AggregatedMetrics(0.0, 0.0, 0.0, 0.0, "", "")
    total_return_mean = float(np.mean([p.total_return for p in pair_list]))
    sharpe_mean = float(np.mean([p.sharpe_ratio for p in pair_list]))
    win_rate_mean = float(np.mean([p.win_rate for p in pair_list]))
    max_drawdown_worst = float(min(p.max_drawdown for p in pair_list))
    best_pair = max(pair_list, key=lambda p: p.sharpe_ratio).symbol
    worst_pair = min(pair_list, key=lambda p: p.sharpe_ratio).symbol
    return AggregatedMetrics(
        total_return_mean=total_return_mean,
        sharpe_mean=sharpe_mean,
        win_rate_mean=win_rate_mean,
        max_drawdown_worst=max_drawdown_worst,
        best_pair=best_pair,
        worst_pair=worst_pair,
    )


def generate_pair_report(
    backtest_results: Dict[str, Dict[str, Any]],
    output_dir: str = "output/reports",
    report_name: Optional[str] = None,
) -> str:
    os.makedirs(output_dir, exist_ok=True)
    report_name = report_name or f"pair_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}"

    pair_list: List[PairMetrics] = []
    raw_results: Dict[str, Any] = {}

    for symbol, result in backtest_results.items():
        perf_metrics = result.get("performance_metrics")
        trades_df = result.get("trades")
        if perf_metrics is None:
            logger.warning("No performance_metrics for %s, skipping", symbol)
            continue

        pair = compute_pair_metrics(symbol, perf_metrics, trades_df)
        pair_list.append(pair)
        raw_results[symbol] = {
            "metrics": asdict(pair),
        }

    aggregated = aggregate_pair_metrics(pair_list)

    report = {
        "report_type": "per_pair_backtest",
        "generated_at": datetime.utcnow().isoformat(),
        "num_pairs": len(pair_list),
        "pairs": pair_list,
        "aggregated": asdict(aggregated),
        "raw_results": raw_results,
    }

    json_path = os.path.join(output_dir, f"{report_name}.json")
    with open(json_path, "w") as f:
        json.dump(report, f, indent=2, default=str)

    logger.info("Per-pair report saved to %s (%d pairs)", json_path, len(pair_list))

    html_path = os.path.join(output_dir, f"{report_name}.html")
    _write_html_report(html_path, report)

    return json_path


def _write_html_report(path: str, report: Dict[str, Any]) -> None:
    pair_rows = ""
    for p in report.get("pairs", []):
        pair_rows += f"""
        <tr>
            <td>{p.symbol}</td>
            <td>{p.total_return:.2%}</td>
            <td>{p.sharpe_ratio:.2f}</td>
            <td>{p.sortino_ratio:.2f}</td>
            <td>{p.max_drawdown:.2%}</td>
            <td>{p.win_rate:.2%}</td>
            <td>{p.profit_factor:.2f}</td>
            <td>{p.total_trades}</td>
            <td>{p.avg_profit_per_trade:.4f}</td>
        </tr>"""

    agg = report.get("aggregated", {})
    html = f"""<!DOCTYPE html>
<html>
<head>
    <title>Per-Pair Backtest Report</title>
    <style>
        :root {{ --bg: #0b1120; --surface: #111827; --elevated: #1a2236; --text: #e2e8f0; --muted: #8892a8; }}
        body {{ background: var(--bg); color: var(--text); font-family: system-ui, sans-serif; padding: 2rem; }}
        h1, h2 {{ margin: 0 0 0.5rem; }}
        .agg {{ display: flex; gap: 1rem; flex-wrap: wrap; margin-bottom: 2rem; }}
        .agg-card {{ background: var(--surface); padding: 1rem 1.5rem; border-radius: 8px; border: 1px solid rgba(255,255,255,0.06); }}
        .agg-card .label {{ color: var(--muted); font-size: 0.8rem; }}
        .agg-card .value {{ font-size: 1.4rem; font-weight: 600; }}
        table {{ width: 100%; border-collapse: collapse; background: var(--surface); border-radius: 8px; overflow: hidden; }}
        th {{ background: var(--elevated); padding: 0.75rem; text-align: left; color: var(--muted); font-weight: 500; font-size: 0.8rem; border-bottom: 1px solid rgba(255,255,255,0.06); }}
        td {{ padding: 0.75rem; border-bottom: 1px solid rgba(255,255,255,0.04); }}
        tr:hover td {{ background: rgba(255,255,255,0.02); }}
        .best {{ color: #4ade80; }}
        .worst {{ color: #f87171; }}
    </style>
</head>
<body>
    <h1>Per-Pair Backtest Report</h1>
    <p style="color: var(--muted);">Generated: {report.get("generated_at", "")} &middot; {report.get("num_pairs", 0)} pairs</p>

    <div class="agg">
        <div class="agg-card"><div class="label">Avg Return</div><div class="value">{agg.get("total_return_mean", 0):.2%}</div></div>
        <div class="agg-card"><div class="label">Avg Sharpe</div><div class="value">{agg.get("sharpe_mean", 0):.2f}</div></div>
        <div class="agg-card"><div class="label">Avg Win Rate</div><div class="value">{agg.get("win_rate_mean", 0):.2%}</div></div>
        <div class="agg-card"><div class="label">Worst DD</div><div class="value">{agg.get("max_drawdown_worst", 0):.2%}</div></div>
        <div class="agg-card"><div class="label">Best Pair</div><div class="value best">{agg.get("best_pair", "")}</div></div>
        <div class="agg-card"><div class="label">Worst Pair</div><div class="value worst">{agg.get("worst_pair", "")}</div></div>
    </div>

    <h2>Per-Pair Comparison</h2>
    <table>
        <thead><tr>
            <th>Symbol</th><th>Return</th><th>Sharpe</th><th>Sortino</th><th>Max DD</th><th>Win Rate</th><th>Profit Factor</th><th>Trades</th><th>Avg Profit</th>
        </tr></thead>
        <tbody>{pair_rows}</tbody>
    </table>
</body>
</html>"""
    with open(path, "w") as f:
        f.write(html)
    logger.info("Per-pair HTML report saved to %s", path)
