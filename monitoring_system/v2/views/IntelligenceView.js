export class IntelligenceView {
  constructor(container, db) { this.container = container; this.db = db; }
  render() {
    this.container.innerHTML = `
      <div class="section"><div class="section-title"><i class="fas fa-rocket"></i> Intelligence Hub</div></div>
      <div class="card" style="margin-bottom:16px">
        <div class="card-title">Market Insights</div>
        <p style="color:var(--colors-text-secondary);font-size:0.85rem">Enter a symbol to get AI-powered multi-timeframe analysis.</p>
        <div style="display:flex;gap:8px;margin-top:12px">
          <input id="intel-symbol" value="SOLUSDT" style="padding:6px 12px;border-radius:var(--radius-sm);border:1px solid var(--colors-border-default);background:var(--colors-background-primary);color:var(--colors-text-primary)">
          <button id="intel-run" class="tf-btn active" style="padding:8px 16px">Analyze</button>
        </div>
      </div>
      <div id="intel-results"></div>
      <div class="section" style="margin-top:24px"><div class="card-title">Macro Summary</div><div id="macro-summary" class="card"><div class="skeleton" style="height:100px"></div></div></div>
      <div class="section"><div class="card-title">Ensemble Status</div><div id="ensemble-status" class="card"><div class="skeleton" style="height:100px"></div></div></div>
    `;
    document.getElementById('intel-run').addEventListener('click', () => this._analyze());
    this._fetchMacro();
    this._fetchEnsemble();
  }
  async _analyze() {
    const sym = document.getElementById('intel-symbol').value;
    const el = document.getElementById('intel-results');
    el.innerHTML = '<div class="skeleton" style="height:200px"></div>';
    try {
      const res = await this.db.fetch('/api/market/insights/' + sym);
      const insights = res.insights || [];
      if (!insights.length) { el.innerHTML = '<div class="card"><p>No insights available for ' + sym + '</p></div>'; return; }
      el.innerHTML = `<div class="card"><div class="card-title"><i class="fas fa-brain"></i> ${sym} — Multi-Timeframe Insights</div><table class="data-table"><thead><tr><th>TF</th><th>Price</th><th>Regime</th><th>Tech</th><th>Sent</th><th>ML</th><th>Combined</th><th>Recommendation</th></tr></thead><tbody>${insights.map(i => `<tr><td>${i.timeframe}</td><td>$${i.price}</td><td>${i.regime}</td><td>${i.tech_score.toFixed(3)}</td><td>${i.sentiment_score.toFixed(3)}</td><td>${i.ml_score.toFixed(3)}</td><td style="font-weight:600;color:${i.combined >= 0.2 ? 'var(--colors-semantic-bullish)' : i.combined <= -0.2 ? 'var(--colors-semantic-bearish)' : 'var(--colors-semantic-neutral)'}">${i.combined.toFixed(3)}</td><td><span class="badge badge-${i.recommendation.includes('BUY') ? 'favored' : i.recommendation.includes('SELL') ? 'avoid' : 'selective'}">${i.recommendation}</span></td></tr>`).join('')}</tbody></table></div>`;
    } catch (e) { el.innerHTML = '<div class="card"><p>Error: ' + e.message + '</p></div>'; }
  }
  async _fetchMacro() {
    try {
      const res = await this.db.fetch('/api/macro/summary');
      const el = document.getElementById('macro-summary');
      if (!el) return;
      const d = res.data || {};
      el.innerHTML = `<div class="card-title">Macro Sentiment</div><table class="data-table"><tbody><tr><td>S&P 500</td><td>${d.sp500 || '--'}</td><td style="color:${parseFloat(d.sp500_change) >= 0 ? 'var(--colors-semantic-bullish)' : 'var(--colors-semantic-bearish)'}">${d.sp500_change ? d.sp500_change + '%' : '--'}</td></tr><tr><td>DXY</td><td>${d.dxy || '--'}</td><td style="color:${parseFloat(d.dxy_change) >= 0 ? 'var(--colors-semantic-bullish)' : 'var(--colors-semantic-bearish)'}">${d.dxy_change ? d.dxy_change + '%' : '--'}</td></tr><tr><td>Gold</td><td>${d.gold || '--'}</td><td style="color:${parseFloat(d.gold_change) >= 0 ? 'var(--colors-semantic-bullish)' : 'var(--colors-semantic-bearish)'}">${d.gold_change ? d.gold_change + '%' : '--'}</td></tr><tr><td>VIX</td><td>${d.vix || '--'}</td></tr></tbody></table>`;
    } catch (e) { const el = document.getElementById('macro-summary'); if (el) el.innerHTML = '<p style="color:var(--colors-text-tertiary)">Macro data unavailable.</p>'; }
  }
  async _fetchEnsemble() {
    try {
      const res = await this.db.fetch('/api/models/ensemble/status');
      const el = document.getElementById('ensemble-status');
      if (!el) return;
      if (!res.trained) { el.innerHTML = '<div class="card-title">Ensemble Status</div><p style="color:var(--colors-text-tertiary)">No trained ensemble found.</p>'; return; }
      el.innerHTML = `<div class="card-title">Ensemble v${res.version}</div><table class="data-table"><tbody><tr><td>Base Learners</td><td>${(res.base_learners || []).join(', ')}</td></tr><tr><td>Meta Learner</td><td>${res.meta_learner}</td></tr><tr><td>WF Rounds</td><td>${res.walk_forward_rounds}</td></tr><tr><td>Calibration</td><td>${res.calibration_size} samples</td></tr></tbody></table>`;
    } catch (e) { const el = document.getElementById('ensemble-status'); if (el) el.innerHTML = '<p style="color:var(--colors-text-tertiary)">Ensemble status unavailable.</p>'; }
  }
  destroy() {}
}
