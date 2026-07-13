export class TradingView {
  constructor(container, db) { this.container = container; this.db = db; }
  render() {
    this.container.innerHTML = `
      <div class="section"><div class="section-title"><i class="fas fa-exchange-alt"></i> Paper Trading</div></div>
      <div class="metrics-row" id="trading-stats"></div>
      <div class="section"><div class="card-title">Open Positions</div><div id="positions-table" class="card"><div class="skeleton" style="height:200px"></div></div></div>
      <div class="section"><div class="card-title">Trade History</div><div id="history-table" class="card"><div class="skeleton" style="height:200px"></div></div></div>
    `;
    this._fetchStats();
    this._fetchPositions();
    this._fetchHistory();
  }
  async _fetchStats() {
    try {
      const [wr, pf] = await Promise.all([this.db.fetch('/api/trading/winrate'), this.db.fetch('/api/trading/profit_factor')]);
      const row = document.getElementById('trading-stats');
      if (!row) return;
      row.innerHTML = `
        <div class="card metric-card"><div class="metric-label">WIN RATE</div><div class="metric-value ${wr.win_rate >= 0.5 ? 'bullish' : 'bearish'}">${(wr.win_rate * 100).toFixed(1)}%</div><div class="metric-footer"><span class="footer-label">Trades</span><span class="footer-value">${wr.total_trades}</span></div></div>
        <div class="card metric-card"><div class="metric-label">PROFIT FACTOR</div><div class="metric-value ${pf.profit_factor >= 1 ? 'bullish' : 'bearish'}">${pf.profit_factor.toFixed(2)}</div><div class="metric-footer"><span class="footer-label">Gross</span><span class="footer-value">$${pf.gross_profit.toFixed(0)}</span></div></div>
      `;
    } catch (e) {}
  }
  async _fetchPositions() {
    try {
      const res = await this.db.fetch('/api/trading/positions');
      const el = document.getElementById('positions-table');
      if (!el) return;
      const pos = res.data || [];
      if (!pos.length) { el.innerHTML = '<div class="card-title">Open Positions</div><p style="color:var(--colors-text-tertiary)">No open positions.</p>'; return; }
      el.innerHTML = `<div class="card-title">Open Positions</div><table class="data-table"><thead><tr><th>Symbol</th><th>Side</th><th>Qty</th><th>Entry</th><th>PnL</th></tr></thead><tbody>${pos.map(p => `<tr><td>${p.symbol}</td><td><span class="badge badge-${p.side === 'LONG' ? 'long' : 'short'}">${p.side}</span></td><td>${p.quantity}</td><td>$${p.entry_price}</td><td style="color:${p.unrealized_pnl >= 0 ? 'var(--colors-semantic-bullish)' : 'var(--colors-semantic-bearish)'}">${p.unrealized_pnl != null ? '$' + p.unrealized_pnl.toFixed(2) : '--'}</td></tr>`).join('')}</tbody></table>`;
    } catch (e) {}
  }
  async _fetchHistory() {
    try {
      const res = await this.db.fetch('/api/trading/history?limit=20');
      const el = document.getElementById('history-table');
      if (!el) return;
      const hist = res.data || [];
      if (!hist.length) { el.innerHTML = '<div class="card-title">Trade History</div><p style="color:var(--colors-text-tertiary)">No trades yet.</p>'; return; }
      el.innerHTML = `<div class="card-title">Trade History</div><table class="data-table"><thead><tr><th>Time</th><th>Symbol</th><th>PnL</th></tr></thead><tbody>${hist.map(h => `<tr><td style="font-size:0.75rem">${h.timestamp ? new Date(h.timestamp).toLocaleString() : '--'}</td><td>${h.symbol}</td><td style="color:${h.realized_pnl >= 0 ? 'var(--colors-semantic-bullish)' : 'var(--colors-semantic-bearish)'}">${h.realized_pnl != null ? '$' + h.realized_pnl.toFixed(2) : '--'}</td></tr>`).join('')}</tbody></table>`;
    } catch (e) {}
  }
  destroy() {}
}
