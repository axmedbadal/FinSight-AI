export class BacktestView {
  constructor(container, db) { this.container = container; this.db = db; this._chart = null; }
  render() {
    this.container.innerHTML = `
      <div class="section"><div class="section-title"><i class="fas fa-history"></i> Backtesting Studio</div></div>
      <div class="card" style="margin-bottom:16px">
        <div style="display:flex;gap:12px;flex-wrap:wrap;align-items:end">
          <div><label class="metric-label" style="display:block;margin-bottom:4px">Symbol</label><select id="bt-symbol" style="padding:6px 12px;border-radius:var(--radius-sm);border:1px solid var(--colors-border-default);background:var(--colors-background-primary);color:var(--colors-text-primary)"><option>SOLUSDT</option><option>XRPUSDT</option><option>SUIUSDT</option><option>DOTUSDT</option><option>ADAUSDT</option><option>XLMUSDT</option></select></div>
          <div><label class="metric-label" style="display:block;margin-bottom:4px">Strategy</label><select id="bt-strategy" style="padding:6px 12px;border-radius:var(--radius-sm);border:1px solid var(--colors-border-default);background:var(--colors-background-primary);color:var(--colors-text-primary)"><option>SMA</option><option>MACD</option><option>AI</option><option>CUSTOM</option></select></div>
          <div><label class="metric-label" style="display:block;margin-bottom:4px">Timeframe</label><select id="bt-tf" style="padding:6px 12px;border-radius:var(--radius-sm);border:1px solid var(--colors-border-default);background:var(--colors-background-primary);color:var(--colors-text-primary)"><option value="1h">1h</option><option value="4h">4h</option><option value="1d">1d</option></select></div>
          <div><label class="metric-label" style="display:block;margin-bottom:4px">Capital</label><input id="bt-capital" type="number" value="100000" style="padding:6px 12px;border-radius:var(--radius-sm);border:1px solid var(--colors-border-default);background:var(--colors-background-primary);color:var(--colors-text-primary);width:120px"></div>
          <button id="bt-run" class="tf-btn active" style="padding:8px 20px">Run Backtest</button>
        </div>
      </div>
      <div class="metrics-row" id="bt-metrics" style="display:none"></div>
      <div class="card" id="bt-chart" style="display:none;min-height:400px"></div>
      <div class="card" id="bt-trades" style="display:none"></div>
    `;
    document.getElementById('bt-run').addEventListener('click', () => this._run());
  }
  async _run() {
    const sym = document.getElementById('bt-symbol').value;
    const strat = document.getElementById('bt-strategy').value;
    const tf = document.getElementById('bt-tf').value;
    const cap = document.getElementById('bt-capital').value;
    const btn = document.getElementById('bt-run');
    btn.textContent = 'Running...'; btn.disabled = true;
    try {
      const res = await this.db.fetch('/api/backtest/run');
      const body = { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ symbol: sym, strategy: strat, timeframe: tf, initialCapital: Number(cap) }) };
      const data = await (await fetch('/api/backtest/run', body)).json();
      if (!data.success) throw new Error(data.error || 'Failed');
      this._showResults(data);
    } catch (e) {
      console.error('Backtest error:', e);
    } finally {
      btn.textContent = 'Run Backtest'; btn.disabled = false;
    }
  }
  _showResults(data) {
    const metricsEl = document.getElementById('bt-metrics');
    const chartEl = document.getElementById('bt-chart');
    const tradesEl = document.getElementById('bt-trades');
    const m = data.metrics || {};
    metricsEl.style.display = 'grid';
    chartEl.style.display = 'block';
    tradesEl.style.display = 'block';
    metricsEl.innerHTML = `
      <div class="card metric-card"><div class="metric-label">RETURN</div><div class="metric-value ${m.total_return >= 0 ? 'bullish' : 'bearish'}">${(m.total_return * 100).toFixed(2)}%</div></div>
      <div class="card metric-card"><div class="metric-label">SHARPE</div><div class="metric-value">${m.sharpe_ratio ? m.sharpe_ratio.toFixed(2) : '--'}</div></div>
      <div class="card metric-card"><div class="metric-label">MAX DD</div><div class="metric-value bearish">${m.max_drawdown ? (m.max_drawdown * 100).toFixed(2) + '%' : '--'}</div></div>
      <div class="card metric-card"><div class="metric-label">WIN RATE</div><div class="metric-value">${m.win_rate ? (m.win_rate * 100).toFixed(1) + '%' : '--'}</div></div>
    `;
    if (data.equity_curve && data.equity_curve.length > 0) {
      chartEl.innerHTML = '<div class="card-title">Equity Curve</div><div id="eq-chart" style="width:100%;height:350px"></div>';
      try {
        const times = data.equity_curve.map(d => d.time);
        const vals = data.equity_curve.map(d => d.value);
        Plotly.newPlot('eq-chart', [{ x: times, y: vals, type: 'scatter', mode: 'lines', line: { color: '#3B82F6', width: 2 } }], { margin: { l: 50, r: 20, t: 20, b: 40 }, paper_bgcolor: 'transparent', plot_bgcolor: 'transparent', xaxis: { color: '#6B7280' }, yaxis: { color: '#6B7280', tickprefix: '$' } }, { responsive: true, displayModeBar: false });
      } catch (e) { chartEl.innerHTML = '<p>Chart rendering failed</p>'; }
    }
    if (data.trades && data.trades.length > 0) {
      tradesEl.innerHTML = `<div class="card-title">Trades (${data.trades.length})</div><table class="data-table"><thead><tr><th>Time</th><th>Type</th><th>Price</th><th>PnL</th></tr></thead><tbody>${data.trades.map(t => `<tr><td style="font-size:0.75rem">${t.timestamp}</td><td>${t.type}</td><td>$${t.price}</td><td style="color:${t.pnl >= 0 ? 'var(--colors-semantic-bullish)' : 'var(--colors-semantic-bearish)'}">$${t.pnl.toFixed(2)}</td></tr>`).join('')}</tbody></table>`;
    }
  }
  destroy() { if (this._chart) { Plotly.purge('eq-chart'); } }
}
