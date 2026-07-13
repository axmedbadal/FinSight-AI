export class ForensicsView {
  constructor(container, db) { this.container = container; this.db = db; }
  render() {
    this.container.innerHTML = `
      <div class="section"><div class="section-title"><i class="fas fa-search"></i> Signal Forensics</div></div>
      <div class="metrics-row" id="forensics-stats"></div>
      <div class="section"><div class="card-title">Recent Signals</div><div id="forensics-signals" class="card"><div class="skeleton" style="height:200px"></div></div></div>
      <div class="section"><div class="card-title">Rejected Signals</div><div id="forensics-rejected" class="card"><div class="skeleton" style="height:200px"></div></div></div>
      <div class="section"><div class="card-title">Signal Gate Analytics</div><div id="forensics-gates" class="card"><div class="skeleton" style="height:200px"></div></div></div>
    `;
    this._fetchStats();
    this._fetchSignals();
    this._fetchRejected();
    this._fetchGates();
  }
  async _fetchStats() {
    try {
      const res = await this.db.fetch('/api/monitoring/signal-analytics?hours=24');
      const el = document.getElementById('forensics-stats');
      if (!el) return;
      const d = res.data || {};
      const perf = d.signal_performance || [];
      const total = perf.length;
      const executed = perf.filter(s => s.executed).length;
      const avgConf = total > 0 ? perf.reduce((a, s) => a + (s.confidence || 0), 0) / total : 0;
      el.innerHTML = `
        <div class="card metric-card"><div class="metric-label">TOTAL SIGNALS</div><div class="metric-value">${total}</div></div>
        <div class="card metric-card"><div class="metric-label">EXECUTED</div><div class="metric-value bullish">${executed}</div></div>
        <div class="card metric-card"><div class="metric-label">AVG CONFIDENCE</div><div class="metric-value">${(avgConf * 100).toFixed(1)}%</div></div>
        <div class="card metric-card"><div class="metric-label">EXEC RATE</div><div class="metric-value ${total > 0 ? 'bullish' : 'neutral'}">${total > 0 ? ((executed / total) * 100).toFixed(0) : 0}%</div></div>
      `;
    } catch (e) {}
  }
  async _fetchSignals() {
    try {
      const res = await this.db.fetch('/api/monitoring/signals?limit=30');
      const el = document.getElementById('forensics-signals');
      if (!el) return;
      const sigs = res.data || [];
      el.innerHTML = `<div class="card-title">Recent Signals</div><table class="data-table"><thead><tr><th>Time</th><th>Symbol</th><th>Type</th><th>Confidence</th><th>Return</th><th>Executed</th></tr></thead><tbody>${sigs.length ? sigs.map(s => `<tr><td style="font-size:0.75rem">${s.timestamp ? new Date(s.timestamp).toLocaleString() : '--'}</td><td>${s.symbol}</td><td><span class="badge badge-${(s.type||'').toLowerCase() === 'buy' ? 'buy' : 'sell'}">${s.type}</span></td><td>${s.confidence != null ? (s.confidence * 100).toFixed(1) + '%' : '--'}</td><td>${s.return != null ? (s.return * 100).toFixed(2) + '%' : '--'}</td><td>${s.executed ? 'Yes' : 'No'}</td></tr>`).join('') : '<tr><td colspan="6" style="color:var(--colors-text-tertiary)">No signals.</td></tr>'}</tbody></table>`;
    } catch (e) {}
  }
  async _fetchRejected() {
    try {
      const res = await this.db.fetch('/api/monitoring/rejected-signals?limit=30');
      const el = document.getElementById('forensics-rejected');
      if (!el) return;
      const rej = res.data || [];
      el.innerHTML = `<div class="card-title">Rejected Signals</div><table class="data-table"><thead><tr><th>Time</th><th>Symbol</th><th>Type</th><th>Confidence</th><th>Reason</th></tr></thead><tbody>${rej.length ? rej.map(r => `<tr><td style="font-size:0.75rem">${r.timestamp ? new Date(r.timestamp).toLocaleString() : '--'}</td><td>${r.symbol}</td><td>${r.signal_type}</td><td>${r.confidence != null ? (r.confidence * 100).toFixed(1) + '%' : '--'}</td><td style="font-size:0.75rem">${r.rejection_reason || '--'}</td></tr>`).join('') : '<tr><td colspan="5" style="color:var(--colors-text-tertiary)">No rejected signals.</td></tr>'}</tbody></table>`;
    } catch (e) {}
  }
  async _fetchGates() {
    try {
      const res = await this.db.fetch('/api/monitoring/signal-analytics?hours=24');
      const el = document.getElementById('forensics-gates');
      if (!el) return;
      el.innerHTML = '<div class="card-title">Signal Gate Analytics</div><p style="color:var(--colors-text-tertiary)">Gate analytics coming soon.</p>';
    } catch (e) {}
  }
  destroy() {}
}
