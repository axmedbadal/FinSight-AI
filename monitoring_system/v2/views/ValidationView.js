export class ValidationView {
  constructor(container, db) {
    this.container = container;
    this.db = db;
    this._subs = [];
    this._pending = [];
    this._divergence = {};
  }

  render() {
    this.container.innerHTML = `
      <div class="section">
        <div class="section-title">Signal Validation</div>
        <p style="color:var(--colors-text-secondary);margin-bottom:var(--spacing-lg)">
          Validate signals against TradingView to calibrate divergence.
        </p>
      </div>
      <div id="drift-banner" class="card" style="margin-bottom:16px;display:none"></div>
      <div class="metrics-row" id="val-metrics"></div>
      <div class="section" style="margin-top:var(--spacing-lg)">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px">
          <div class="section-title" style="margin:0">Pending Signals</div>
          <button class="theme-toggle" id="export-csv-btn"><i class="fas fa-download"></i> Export CSV</button>
        </div>
        <div class="card" id="pending-table"><div class="skeleton" style="height:200px"></div></div>
      </div>
      <div class="section" style="margin-top:var(--spacing-lg)">
        <div class="section-title">Divergence Summary</div>
        <div class="card" id="divergence-panel"><div class="skeleton" style="height:150px"></div></div>
      </div>
      <div class="modal-overlay" id="validate-modal" style="display:none">
        <div class="modal">
          <div class="card-title" style="margin-bottom:16px">Validate Signal</div>
          <div id="modal-signal-info"></div>
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-top:16px">
            <div>
              <label class="metric-label">TV Actual Entry</label>
              <input type="number" step="any" id="tv-entry" style="width:100%;padding:8px;border:1px solid var(--border-default);border-radius:var(--radius-sm);background:var(--background-primary);color:var(--text-primary)">
            </div>
            <div>
              <label class="metric-label">TV Actual Stop</label>
              <input type="number" step="any" id="tv-stop" style="width:100%;padding:8px;border:1px solid var(--border-default);border-radius:var(--radius-sm);background:var(--background-primary);color:var(--text-primary)">
            </div>
            <div>
              <label class="metric-label">TV Actual Exit</label>
              <input type="number" step="any" id="tv-exit" style="width:100%;padding:8px;border:1px solid var(--border-default);border-radius:var(--radius-sm);background:var(--background-primary);color:var(--text-primary)">
            </div>
          </div>
          <div style="display:flex;gap:8px;margin-top:16px;justify-content:flex-end">
            <button class="theme-toggle" id="modal-cancel">Cancel</button>
            <button style="padding:8px 16px;border:none;border-radius:var(--radius-sm);background:var(--accent-primary);color:#fff;cursor:pointer;font-weight:600" id="modal-save">Save Validation</button>
          </div>
        </div>
      </div>
    `;
    this._loadPending();
    this._loadDivergence();
    this._loadDrift();
    this._bindEvents();
    this._sub = (data) => this._loadPending();
    this.db.subscribe('validation_update', this._sub);
    this._subs.push(['validation_update', this._sub]);
  }

  async _loadPending() {
    try {
      const res = await this.db.fetch('/api/validation/pending');
      this._pending = res.data || [];
      this._renderPending();
      this._renderMetrics();
    } catch (e) {}
  }

  async _loadDivergence() {
    try {
      const res = await this.db.fetch('/api/validation/divergence');
      this._divergence = res.data || {};
      this._renderDivergence();
    } catch (e) {}
  }

  async _loadDrift() {
    try {
      const res = await this.db.fetch('/api/validation/drift-summary');
      const d = res.data || {};
      const banner = document.getElementById('drift-banner');
      if (!banner) return;
      if (d.overall_status === 'DEGRADED' && d.alerts && d.alerts.length > 0) {
        banner.style.display = 'block';
        banner.innerHTML = `<div class="card-title" style="color:var(--colors-semantic-bearish)"><i class="fas fa-exclamation-triangle"></i> Drift Alert</div>` +
          d.alerts.map(a => `<p style="color:var(--colors-text-secondary);font-size:var(--typography-size-body)">${a.symbol}: avg divergence ${a.avg_divergence.toFixed(2)}% (${a.sample_size} samples)</p>`).join('');
      }
    } catch (e) {}
  }

  _renderMetrics() {
    const el = document.getElementById('val-metrics');
    if (!el) return;
    const total = this._pending.length;
    const div = this._divergence;
    el.innerHTML = `
      <div class="metric-card card"><div class="metric-label">Pending</div><div class="metric-value neutral">${total}</div><div class="metric-footer"><span class="footer-label">Signals</span><span class="footer-value">${total}</span></div></div>
      <div class="metric-card card"><div class="metric-label">Validated</div><div class="metric-value">${div.total || 0}</div><div class="metric-footer"><span class="footer-label">Total</span><span class="footer-value">${div.total || 0}</span></div></div>
      <div class="metric-card card"><div class="metric-label">Avg Divergence</div><div class="metric-value ${(div.avg_divergence || 0) > 0.15 ? 'bearish' : 'bullish'}">${(div.avg_divergence || 0).toFixed(2)}%</div><div class="metric-footer"><span class="footer-label">Target</span><span class="footer-value">&lt;0.15%</span></div></div>
      <div class="metric-card card"><div class="metric-label">Win Rate</div><div class="metric-value ${(div.win_rate || 0) >= 0.5 ? 'bullish' : 'bearish'}">${((div.win_rate || 0) * 100).toFixed(1)}%</div><div class="metric-footer"><span class="footer-label">Validated</span><span class="footer-value">${div.total || 0}</span></div></div>
    `;
  }

  _renderPending() {
    const el = document.getElementById('pending-table');
    if (!el) return;
    if (this._pending.length === 0) {
      el.innerHTML = '<div class="card-title"><i class="fas fa-check-circle"></i> No Pending Signals</div><p style="color:var(--colors-text-tertiary)">All signals have been validated.</p>';
      return;
    }
    el.innerHTML = `
      <table class="data-table">
        <thead><tr><th>Time</th><th>Symbol</th><th>TF</th><th>Dir</th><th>Entry</th><th>Stop</th><th>Regime</th><th>Conf</th><th></th></tr></thead>
        <tbody>
          ${this._pending.map(s => `
            <tr>
              <td style="font-size:0.75rem">${s.timestamp ? new Date(s.timestamp).toLocaleString() : '--'}</td>
              <td>${s.symbol}</td>
              <td>${s.timeframe}</td>
              <td><span class="badge badge-${s.direction === 'BUY' ? 'buy' : 'sell'}">${s.direction}</span></td>
              <td>$${s.entry_price.toFixed(2)}</td>
              <td>$${s.stop_price.toFixed(2)}</td>
              <td>${s.regime}</td>
              <td>${(s.council_confidence * 100).toFixed(1)}%</td>
              <td><button class="theme-toggle validate-btn" data-sid="${s.signal_id}" data-entry="${s.entry_price}" data-stop="${s.stop_price}">Validate</button></td>
            </tr>
          `).join('')}
        </tbody>
      </table>
    `;
  }

  _renderDivergence() {
    const el = document.getElementById('divergence-panel');
    if (!el) return;
    const d = this._divergence;
    if (!d.by_symbol || Object.keys(d.by_symbol).length === 0) {
      el.innerHTML = '<p style="color:var(--colors-text-tertiary)">No divergence data yet. Validate signals to see statistics.</p>';
      return;
    }
    el.innerHTML = `
      <div class="card-title"><i class="fas fa-chart-bar"></i> Divergence by Symbol</div>
      <table class="data-table">
        <thead><tr><th>Symbol</th><th>Avg Divergence</th></tr></thead>
        <tbody>
          ${Object.entries(d.by_symbol).map(([sym, div]) => `
            <tr>
              <td>${sym}</td>
              <td style="color:${div > 0.15 ? 'var(--colors-semantic-bearish)' : 'var(--colors-semantic-bullish)'}">${div.toFixed(2)}%</td>
            </tr>
          `).join('')}
        </tbody>
      </table>
      ${d.by_regime && Object.keys(d.by_regime).length > 0 ? `
        <div class="card-title" style="margin-top:16px"><i class="fas fa-layer-group"></i> Divergence by Regime</div>
        <table class="data-table">
          <thead><tr><th>Regime</th><th>Avg Divergence</th></tr></thead>
          <tbody>
            ${Object.entries(d.by_regime).map(([reg, div]) => `
              <tr>
                <td>${reg}</td>
                <td style="color:${div > 0.15 ? 'var(--colors-semantic-bearish)' : 'var(--colors-semantic-bullish)'}">${div.toFixed(2)}%</td>
              </tr>
            `).join('')}
          </tbody>
        </table>
      ` : ''}
    `;
  }

  _bindEvents() {
    this.container.addEventListener('click', (e) => {
      const btn = e.target.closest('.validate-btn');
      if (btn) {
        const sid = btn.dataset.sid;
        const entry = btn.dataset.entry;
        const stop = btn.dataset.stop;
        this._openModal(sid, parseFloat(entry), parseFloat(stop));
      }
      if (e.target.id === 'export-csv-btn') this._exportCSV();
      if (e.target.id === 'modal-cancel') this._closeModal();
      if (e.target.id === 'modal-save') this._saveValidation();
    });
  }

  _openModal(signalId, entry, stop) {
    const modal = document.getElementById('validate-modal');
    const info = document.getElementById('modal-signal-info');
    if (!modal || !info) return;
    const s = this._pending.find(p => p.signal_id === signalId);
    if (!s) return;
    info.innerHTML = `
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;font-size:var(--typography-size-body)">
        <div><span style="color:var(--colors-text-tertiary)">Symbol:</span> ${s.symbol}</div>
        <div><span style="color:var(--colors-text-tertiary)">Direction:</span> <span class="badge badge-${s.direction === 'BUY' ? 'buy' : 'sell'}">${s.direction}</span></div>
        <div><span style="color:var(--colors-text-tertiary)">Entry:</span> $${s.entry_price.toFixed(2)}</div>
        <div><span style="color:var(--colors-text-tertiary)">Stop:</span> $${s.stop_price.toFixed(2)}</div>
      </div>
    `;
    document.getElementById('tv-entry').value = entry;
    document.getElementById('tv-stop').value = stop;
    document.getElementById('tv-exit').value = '';
    modal.dataset.signalId = signalId;
    modal.style.display = 'flex';
  }

  _closeModal() {
    const modal = document.getElementById('validate-modal');
    if (modal) modal.style.display = 'none';
  }

  async _saveValidation() {
    const modal = document.getElementById('validate-modal');
    if (!modal) return;
    const signalId = modal.dataset.signalId;
    const tvEntry = parseFloat(document.getElementById('tv-entry').value);
    const tvStop = parseFloat(document.getElementById('tv-stop').value);
    const tvExit = parseFloat(document.getElementById('tv-exit').value);
    if (isNaN(tvEntry) || isNaN(tvExit)) {
      alert('Entry and Exit are required');
      return;
    }
    try {
      await this.db.fetch('/api/validation/record', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ signal_id: signalId, tv_actual_entry: tvEntry, tv_actual_stop: tvStop, tv_actual_exit: tvExit }),
      });
      this._closeModal();
      this._loadPending();
      this._loadDivergence();
      this._loadDrift();
    } catch (e) {
      alert('Failed to save: ' + e.message);
    }
  }

  _exportCSV() {
    if (this._pending.length === 0) return;
    const headers = ['signal_id', 'timestamp', 'symbol', 'timeframe', 'direction', 'entry_price', 'stop_price', 'regime', 'council_confidence'];
    const rows = this._pending.map(s => headers.map(h => s[h]).join(','));
    const csv = [headers.join(','), ...rows].join('\n');
    const blob = new Blob([csv], { type: 'text/csv' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url; a.download = 'pending_signals.csv'; a.click();
    URL.revokeObjectURL(url);
  }

  destroy() {
    this._subs.forEach(([e, cb]) => this.db.unsubscribe(e, cb));
    this._subs = [];
  }
}
