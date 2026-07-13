import { MetricCard } from '../static/js/components/MetricCard.js';

export class OverviewView {
  constructor(container, dataBridge) {
    this.container = container;
    this.db = dataBridge;
    this.cards = {};
    this._subs = [];
  }

  render() {
    this.container.innerHTML = `
      <div class="greeting-section">
        <h1 class="greeting-title">Good ${this._greeting()}, Trader</h1>
        <p class="greeting-sub">Here is your market intelligence for today.</p>
        <div class="greeting-meta">
          <span class="live-badge">LIVE - BINANCE</span>
        </div>
      </div>
      <div class="macro-bar" id="macro-bar"></div>
      <div class="metrics-row" id="metrics-row"></div>
      <div class="section">
        <div class="section-title">AI Council</div>
        <div class="card" id="council-card"><div class="skeleton" style="height:120px"></div></div>
      </div>
      <div class="section">
        <div class="section-title">Recent Signals</div>
        <div id="recent-signals" class="card"><div class="skeleton" style="height:200px"></div></div>
      </div>
      <div class="section">
        <div class="section-title">Equity Curve</div>
        <div id="equity-chart" class="card" style="height:280px;position:relative"><div class="skeleton" style="height:100%"></div></div>
      </div>
      <div class="section">
        <div class="section-title">System Health</div>
        <div id="system-health" class="card"><div class="skeleton" style="height:120px"></div></div>
      </div>
    `;
    this._mountMetricCards();
    this._fetchMacro();
    this._fetchCouncil();
    this._fetchSignals();
    this._fetchEquity();
    this._fetchHealth();
  }

  _greeting() {
    const h = new Date().getHours();
    if (h < 12) return 'Morning';
    if (h < 17) return 'Afternoon';
    return 'Evening';
  }

  _mountMetricCards() {
    const row = document.getElementById('metrics-row');
    if (!row) return;
    const cfg = [
      { label: 'WIN RATE', valueKey: 'win_rate', formatValue: (d) => d.win_rate != null ? (d.win_rate * 100).toFixed(1) + '%' : '--', footerLabel: 'Trades', footerValueKey: 'total_trades', semanticClass: (d) => d.win_rate >= 0.6 ? 'bullish' : d.win_rate >= 0.45 ? 'neutral' : 'bearish' },
      { label: 'PROFIT FACTOR', valueKey: 'profit_factor', formatValue: (d) => d.profit_factor != null ? d.profit_factor.toFixed(2) : '--', footerLabel: 'Gross', footerValueKey: 'gross_profit', semanticClass: (d) => d.profit_factor >= 1.5 ? 'bullish' : d.profit_factor >= 1.0 ? 'neutral' : 'bearish' },
      { label: 'PORTFOLIO', valueKey: 'portfolio_value', formatValue: (d) => d.portfolio_value != null ? '$' + Number(d.portfolio_value).toLocaleString() : '--', footerLabel: 'PnL', footerValueKey: 'total_pnl', semanticClass: (d) => d.total_pnl >= 0 ? 'bullish' : 'bearish' },
      { label: 'REGIME', valueKey: 'regime', formatValue: (d) => d.regime ? d.regime.toUpperCase() : '--', footerLabel: 'Confidence', footerValueKey: 'regime_confidence', semanticClass: (d) => d.regime === 'RISK_ON' ? 'bullish' : d.regime === 'RISK_OFF' ? 'bearish' : 'neutral' },
      { label: 'SIGNALS TODAY', valueKey: 'signal_count', formatValue: (d) => d.signal_count != null ? d.signal_count : '--', footerLabel: 'Active', footerValueKey: 'active_positions', semanticClass: () => 'neutral' },
    ];
    cfg.forEach((c) => {
      const card = new MetricCard({ container: row, ...c });
      card.render();
      this.cards[c.label] = card;
    });
  }

  async _fetchMacro() {
    try {
      const res = await this.db.fetch('/api/macro/summary');
      const bar = document.getElementById('macro-bar');
      if (!bar || !res.data) return;
      const items = [
        { label: 'S&P 500', value: res.data.sp500 || '--', change: res.data.sp500_change },
        { label: 'DXY', value: res.data.dxy || '--', change: res.data.dxy_change },
        { label: 'Gold', value: res.data.gold || '--', change: res.data.gold_change },
        { label: 'VIX', value: res.data.vix || '--', change: res.data.vix_change },
      ];
      bar.innerHTML = items.map((m) => `
        <div class="macro-item">
          <div class="macro-item-label">${m.label}</div>
          <div class="macro-item-value">${m.value}</div>
          ${m.change != null ? `<div class="macro-item-change ${parseFloat(m.change) >= 0 ? 'positive' : 'negative'}">${parseFloat(m.change) >= 0 ? '+' : ''}${m.change}%</div>` : ''}
        </div>
      `).join('');
    } catch (e) {
      const bar = document.getElementById('macro-bar');
      if (bar) bar.innerHTML = '<div class="macro-item"><div class="macro-item-label">Macro</div><div class="macro-item-value">Unavailable</div></div>';
    }
  }

  async _fetchCouncil() {
    try {
      const res = await this.db.fetch('/api/monitoring/council-state');
      const el = document.getElementById('council-card');
      if (!el || !res.data) return;
      const d = res.data;
      el.innerHTML = `
        <div class="card-title"><i class="fas fa-brain"></i> AI Council</div>
        <div class="metrics-row" style="margin-bottom:0">
          <div><div class="metric-label">Regime</div><div class="metric-value neutral" style="font-size:1rem">${d.regime || 'UNKNOWN'}</div></div>
          <div><div class="metric-label">ML Score</div><div class="metric-value" style="font-size:1rem">${d.ml_prediction != null ? d.ml_prediction.toFixed(3) : '--'}</div></div>
          <div><div class="metric-label">Sentiment</div><div class="metric-value" style="font-size:1rem">${d.sentiment != null ? d.sentiment.toFixed(3) : '--'}</div></div>
          <div><div class="metric-label">Agents</div><div class="metric-value" style="font-size:1rem">${d.agent_count || 0}</div></div>
        </div>
        ${d.agent_signals ? '<div style="margin-top:12px;font-size:0.8rem;color:var(--colors-text-secondary)">' +
          d.agent_signals.map((a) => `<span style="margin-right:8px">${a.agent_name}: ${(a.confidence * 100).toFixed(0)}%</span>`).join('') +
          '</div>' : ''}
      `;
    } catch (e) {}
  }

  async _fetchSignals() {
    try {
      const res = await this.db.fetch('/api/monitoring/signals?limit=10');
      const el = document.getElementById('recent-signals');
      if (!el) return;
      const sigs = res.data || [];
      if (sigs.length === 0) {
        el.innerHTML = '<div class="card-title"><i class="fas fa-signal"></i> Recent Signals</div><p style="color:var(--text-tertiary)">No signals yet.</p>';
        return;
      }
      el.innerHTML = `
        <div class="card-title"><i class="fas fa-signal"></i> Recent Signals</div>
        <div class="virtual-scroll-container" style="max-height:300px">
        <table class="data-table">
          <thead><tr><th>Time</th><th>Symbol</th><th>Type</th><th>Confidence</th><th>Return</th><th>MTF</th><th>Meta-Label</th></tr></thead>
          <tbody>
            ${sigs.map((s) => {
              const ts = this._formatTimestamp(s.timestamp);
              const mtfHtml = this._renderMTF(s.mtf_alignment || {});
              const metaHtml = this._renderMetaLabel(s.meta_prob_success);
              return `<tr>
                <td style="font-size:0.75rem;font-family:var(--typography-family-monospace)">${ts}</td>
                <td>${s.symbol || '--'}</td>
                <td><span class="badge badge-${(s.type || '').toLowerCase() === 'buy' ? 'buy' : (s.type || '').toLowerCase() === 'sell' ? 'sell' : 'hold'}">${s.type || '--'}</span></td>
                <td>${s.confidence != null ? (s.confidence * 100).toFixed(1) + '%' : '--'}</td>
                <td style="color:${s.return >= 0 ? 'var(--semantic-bullish)' : 'var(--semantic-bearish)'}">${s.return != null ? (s.return * 100).toFixed(2) + '%' : '--'}</td>
                <td>${mtfHtml}</td>
                <td>${metaHtml}</td>
              </tr>`;
            }).join('')}
          </tbody>
        </table>
        </div>
      `;
    } catch (e) {}
  }

  _formatTimestamp(ts) {
    if (!ts) return '--';
    try {
      const d = new Date(ts);
      if (isNaN(d.getTime())) return ts;
      const pad = (n) => String(n).padStart(2, '0');
      return `${d.getFullYear()}-${pad(d.getMonth()+1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
    } catch { return ts; }
  }

  _renderMTF(mtf) {
    if (!mtf || typeof mtf !== 'object' || Object.keys(mtf).length === 0) return '<span style="color:var(--text-tertiary)">--</span>';
    return Object.entries(mtf).slice(0, 4).map(([tf, aligned]) => {
      const ok = aligned === true || aligned === 'aligned' || aligned === 1;
      const color = ok ? 'var(--semantic-bullish)' : 'var(--semantic-bearish)';
      const icon = ok ? '\u2713' : '\u2717';
      return `<span style="color:${color};font-size:0.7rem;margin-right:4px">${icon}${tf}</span>`;
    }).join('');
  }

  _renderMetaLabel(prob) {
    if (prob == null) return '<span style="color:var(--text-tertiary)">--</span>';
    const p = parseFloat(prob);
    const color = p > 0.85 ? 'var(--semantic-bullish)' : p >= 0.75 ? 'var(--semantic-neutral)' : 'var(--semantic-bearish)';
    return `<span style="color:${color};font-weight:600;font-size:0.8rem">${(p * 100).toFixed(0)}%</span>`;
  }

  async _fetchHealth() {
    try {
      const res = await this.db.fetch('/api/monitoring/components/status');
      const el = document.getElementById('system-health');
      if (!el || !res.data) return;
      const comps = res.data.components || {};
      el.innerHTML = `
        <div class="card-title"><i class="fas fa-heartbeat"></i> System Health</div>
        <table class="data-table">
          <thead><tr><th>Component</th><th>Status</th><th>Response</th><th>Errors</th></tr></thead>
          <tbody>
            ${Object.entries(comps).map(([name, info]) => `
              <tr>
                <td>${name}</td>
                <td><span class="badge badge-${info.status === 'healthy' ? 'favored' : info.status === 'degraded' ? 'selective' : 'avoid'}">${info.status || 'unknown'}</span></td>
                <td>${info.response_time != null ? info.response_time.toFixed(0) + 'ms' : '--'}</td>
                <td>${info.error_count || 0}</td>
              </tr>
            `).join('')}
          </tbody>
        </table>
      `;
    } catch (e) {}
  }

  async _fetchEquity() {
    try {
      const [statsRes, pfRes] = await Promise.all([
        this.db.fetch('/api/trading/stats'),
        this.db.fetch('/api/trading/profit_factor').catch(() => ({ profit_factor: 1.0, gross_profit: 0 })),
      ]);
      const el = document.getElementById('equity-chart');
      if (!el) return;
      const stats = statsRes.data || statsRes.stats || {};
      const equity = stats.equity || stats.portfolio_value || 100000;
      const winRate = stats.win_rate || 0;
      const sharpe = stats.sharpe_ratio || 0;
      const maxDD = stats.max_drawdown || 0;
      const pf = pfRes.profit_factor || 1.0;
      el.innerHTML = `
        <div class="card-title"><i class="fas fa-chart-area"></i> Equity Curve</div>
        <div style="display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin-bottom:16px">
          <div><div class="metric-label">Equity</div><div class="metric-value bullish" style="font-size:1rem">$${Number(equity).toLocaleString(undefined,{maximumFractionDigits:0})}</div></div>
          <div><div class="metric-label">Win Rate</div><div class="metric-value ${winRate>=0.5?'bullish':'bearish'}" style="font-size:1rem">${(winRate*100).toFixed(1)}%</div></div>
          <div><div class="metric-label">Sharpe</div><div class="metric-value ${sharpe>=1?'bullish':'neutral'}" style="font-size:1rem">${sharpe.toFixed(2)}</div></div>
          <div><div class="metric-label">Max DD</div><div class="metric-value bearish" style="font-size:1rem">${(maxDD*100).toFixed(1)}%</div></div>
        </div>
        <div style="font-size:0.8rem;color:var(--text-secondary)">
          <span>Profit Factor: <strong style="color:${pf>=1.5?'var(--semantic-bullish)':'var(--semantic-neutral)'}">${pf.toFixed(2)}</span></span>
          <span style="margin-left:16px">Time: <span style="color:var(--text-tertiary)">${new Date().toLocaleTimeString()}</span></span>
        </div>
      `;
    } catch (e) {
      const el = document.getElementById('equity-chart');
      if (el) el.innerHTML = '<div class="card-title"><i class="fas fa-chart-area"></i> Equity Curve</div><p style="color:var(--text-tertiary)">No equity data yet.</p>';
    }
  }

  destroy() {
    this._subs.forEach(([e, cb]) => this.db.unsubscribe(e, cb));
    this._subs = [];
  }
}
