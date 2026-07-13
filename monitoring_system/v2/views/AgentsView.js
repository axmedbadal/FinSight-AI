export class AgentsView {
  constructor(container, db) { this.container = container; this.db = db; }
  render() {
    this.container.innerHTML = `
      <div class="section"><div class="section-title"><i class="fas fa-users"></i> Agent Management</div></div>
      <div class="card" id="agent-council"><div class="skeleton" style="height:200px"></div></div>
      <div class="section" style="margin-top:16px"><div class="card-title">Probation Status</div><div id="probation-status" class="card"><div class="skeleton" style="height:100px"></div></div></div>
    `;
    this._fetchCouncil();
    this._fetchProbation();
  }
  async _fetchCouncil() {
    try {
      const res = await this.db.fetch('/api/monitoring/council-state');
      const el = document.getElementById('agent-council');
      if (!el || !res.data) return;
      const d = res.data;
      const agents = d.agent_signals || [];
      el.innerHTML = `
        <div class="card-title"><i class="fas fa-brain"></i> AI Council — ${d.regime || 'UNKNOWN'}</div>
        <table class="data-table"><thead><tr><th>Agent</th><th>Direction</th><th>Confidence</th><th>Rationale</th></tr></thead><tbody>
          ${agents.length ? agents.map(a => `<tr><td>${a.agent_name || a.name || '--'}</td><td><span class="badge badge-${(a.signal_type || '').toLowerCase().includes('bull') || (a.signal_type || '').toLowerCase().includes('buy') ? 'long' : (a.signal_type || '').toLowerCase().includes('bear') || (a.signal_type || '').toLowerCase().includes('sell') ? 'short' : 'selective'}">${a.signal_type || '--'}</span></td><td>${a.confidence != null ? (a.confidence * 100).toFixed(1) + '%' : '--'}</td><td style="font-size:0.75rem;max-width:300px;overflow:hidden;text-overflow:ellipsis">${a.rationale || '--'}</td></tr>`).join('') : '<tr><td colspan="4" style="color:var(--colors-text-tertiary)">No agent signals available.</td></tr>'}
        </tbody></table>
      `;
    } catch (e) {}
  }
  async _fetchProbation() {
    try {
      const res = await this.db.fetch('/api/models/probation');
      const el = document.getElementById('probation-status');
      if (!el) return;
      const d = res.data || {};
      const models = d.models || [];
      if (!models.length) { el.innerHTML = '<p style="color:var(--colors-text-tertiary)">No models on probation.</p>'; return; }
      el.innerHTML = `<table class="data-table"><thead><tr><th>Model</th><th>Reason</th><th>Start</th></tr></thead><tbody>${models.map(m => `<tr><td>${m.name || m.model_name}</td><td>${m.reason || '--'}</td><td style="font-size:0.75rem">${m.start_time || '--'}</td></tr>`).join('')}</tbody></table>`;
    } catch (e) { const el = document.getElementById('probation-status'); if (el) el.innerHTML = '<p style="color:var(--colors-text-tertiary)">Probation data unavailable.</p>'; }
  }
  destroy() {}
}
