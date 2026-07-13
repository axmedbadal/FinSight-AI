export class AssetDetailView {
  constructor(container, db, params) {
    this.container = container;
    this.db = db;
    this.symbol = params?.symbol || 'SOLUSDT';
    this.timeframe = '1h';
    this._chartEl = null;
  }

  render() {
    this.container.innerHTML = `
      <div class="asset-detail-view">
        <header class="asset-header">
          <div style="display:flex;align-items:center;gap:12px">
            <a href="#overview" style="color:var(--colors-text-secondary);text-decoration:none;font-size:1.2rem"><i class="fas fa-arrow-left"></i></a>
            <span style="font-size:var(--typography-size-h1);font-weight:var(--typography-weight-bold)">${this.symbol}</span>
            <span class="live-badge">LIVE</span>
          </div>
          <div style="display:flex;align-items:center;gap:16px">
            <span style="font-size:var(--typography-size-dataLg);font-weight:var(--typography-weight-bold)" id="asset-price">--</span>
            <div class="tf-group">
              <button class="tf-btn${this.timeframe === '5m' ? ' active' : ''}" data-tf="5m">5m</button>
              <button class="tf-btn${this.timeframe === '15m' ? ' active' : ''}" data-tf="15m">15m</button>
              <button class="tf-btn${this.timeframe === '1h' ? ' active' : ''}" data-tf="1h">1h</button>
              <button class="tf-btn${this.timeframe === '4h' ? ' active' : ''}" data-tf="4h">4h</button>
              <button class="tf-btn${this.timeframe === '1d' ? ' active' : ''}" data-tf="1d">1d</button>
            </div>
          </div>
        </header>
        <div class="asset-body">
          <div class="chart-area" id="asset-chart" style="min-height:400px"></div>
          <aside class="right-panel" id="asset-panel">
            <div class="card" style="margin-bottom:12px"><div class="card-title"><i class="fas fa-info-circle"></i> Info</div><div id="asset-info"><div class="skeleton" style="height:100px"></div></div></div>
            <div class="card" style="margin-bottom:12px"><div class="card-title"><i class="fas fa-brain"></i> AI Insight</div><div id="asset-insight"><div class="skeleton" style="height:150px"></div></div></div>
            <div class="card"><div class="card-title"><i class="fas fa-chart-bar"></i> Recent</div><div id="asset-recent"><div class="skeleton" style="height:100px"></div></div></div>
          </aside>
        </div>
      </div>
    `;
    this._bindTFButtons();
    this._fetchChart();
    this._fetchInfo();
    this._fetchInsight();
    this._fetchRecent();
  }

  _bindTFButtons() {
    document.querySelectorAll('.asset-header .tf-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        this.timeframe = btn.dataset.tf;
        document.querySelectorAll('.asset-header .tf-btn').forEach((b) => b.classList.remove('active'));
        btn.classList.add('active');
        this._fetchChart();
      });
    });
  }

  async _fetchChart() {
    try {
      const res = await this.db.fetch(`/api/market/data/${this.symbol}?timeframe=${this.timeframe}`);
      const el = document.getElementById('asset-chart');
      if (!el) return;
      if (!res.data || !res.data.length) { el.innerHTML = '<p style="color:var(--colors-text-tertiary)">No chart data available.</p>'; return; }
      el.innerHTML = '<div id="candle-chart" style="width:100%;height:100%"></div>';
      const ohlc = res.data;
      const dates = ohlc.map(d => new Date(d.x));
      const opens = ohlc.map(d => d.o);
      const highs = ohlc.map(d => d.h);
      const lows = ohlc.map(d => d.l);
      const closes = ohlc.map(d => d.c);
      const lastClose = closes[closes.length - 1];
      const priceEl = document.getElementById('asset-price');
      if (priceEl) priceEl.textContent = '$' + (lastClose || '--');
      Plotly.newPlot('candle-chart', [{
        x: dates, open: opens, high: highs, low: lows, close: closes,
        type: 'candlestick', increasing: { line: { color: '#22C55E' } }, decreasing: { line: { color: '#EF4444' } }
      }], {
        margin: { l: 50, r: 20, t: 10, b: 40 },
        paper_bgcolor: 'transparent', plot_bgcolor: 'transparent',
        xaxis: { color: '#6B7280', gridcolor: 'rgba(42,43,53,0.5)' },
        yaxis: { color: '#6B7280', gridcolor: 'rgba(42,43,53,0.5)' },
        showlegend: false
      }, { responsive: true, displayModeBar: false });
    } catch (e) {
      const el = document.getElementById('asset-chart');
      if (el) el.innerHTML = '<p style="color:var(--colors-text-tertiary)">Chart unavailable.</p>';
    }
  }

  async _fetchInfo() {
    try {
      const res = await this.db.fetch(`/api/market/data/${this.symbol}?timeframe=1d`);
      const el = document.getElementById('asset-info');
      if (!el) return;
      const d = res.data || [];
      if (!d.length) { el.innerHTML = '<p>No data</p>'; return; }
      const last = d[d.length - 1];
      const prev = d[d.length - 2] || last;
      const change = prev.c ? ((last.c - prev.c) / prev.c * 100) : 0;
      el.innerHTML = `<table class="data-table"><tbody>
        <tr><td>Current</td><td style="font-weight:600">$${last.c}</td></tr>
        <tr><td>Open</td><td>$${last.o}</td></tr>
        <tr><td>High</td><td>$${last.h}</td></tr>
        <tr><td>Low</td><td>$${last.l}</td></tr>
        <tr><td>Change</td><td style="color:${change >= 0 ? 'var(--colors-semantic-bullish)' : 'var(--colors-semantic-bearish)'}">${change >= 0 ? '+' : ''}${change.toFixed(2)}%</td></tr>
      </tbody></table>`;
    } catch (e) {}
  }

  async _fetchInsight() {
    try {
      const res = await this.db.fetch(`/api/market/insights/${this.symbol}`);
      const el = document.getElementById('asset-insight');
      if (!el) return;
      const insights = res.insights || [];
      if (!insights.length) { el.innerHTML = '<p style="color:var(--colors-text-tertiary)">No AI insights available.</p>'; return; }
      const primary = insights.find(i => i.timeframe === '1h') || insights[0];
      el.innerHTML = `<div style="margin-bottom:8px"><span class="badge badge-${primary.recommendation.includes('BUY') ? 'favored' : primary.recommendation.includes('SELL') ? 'avoid' : 'selective'}">${primary.recommendation}</span></div>
        <table class="data-table"><tbody>
          <tr><td>Regime</td><td>${primary.regime}</td></tr>
          <tr><td>Combined</td><td style="font-weight:600;color:${primary.combined >= 0.2 ? 'var(--colors-semantic-bullish)' : primary.combined <= -0.2 ? 'var(--colors-semantic-bearish)' : 'var(--colors-semantic-neutral)'}">${primary.combined.toFixed(3)}</td></tr>
          <tr><td>Position</td><td>${(primary.position_size * 100).toFixed(1)}%</td></tr>
        </tbody></table>`;
    } catch (e) { const el = document.getElementById('asset-insight'); if (el) el.innerHTML = '<p style="color:var(--colors-text-tertiary)">Insight unavailable.</p>'; }
  }

  async _fetchRecent() {
    try {
      const res = await this.db.fetch('/api/monitoring/signals?limit=10');
      const el = document.getElementById('asset-recent');
      if (!el) return;
      const sigs = (res.data || []).filter(s => s.symbol === this.symbol);
      if (!sigs.length) { el.innerHTML = '<p style="color:var(--colors-text-tertiary)">No recent signals for this symbol.</p>'; return; }
      el.innerHTML = `<table class="data-table"><thead><tr><th>Type</th><th>Conf</th></tr></thead><tbody>${sigs.map(s => `<tr><td><span class="badge badge-${(s.type||'').toLowerCase() === 'buy' ? 'buy' : 'sell'}">${s.type}</span></td><td>${s.confidence != null ? (s.confidence * 100).toFixed(0) + '%' : '--'}</td></tr>`).join('')}</tbody></table>`;
    } catch (e) {}
  }

  destroy() {}
}
