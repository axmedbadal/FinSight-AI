export class SettingsView {
  constructor(container, db) { this.container = container; this.db = db; }
  render() {
    this.container.innerHTML = `
      <div class="section"><div class="section-title"><i class="fas fa-cog"></i> Settings</div></div>
      <div class="card" id="settings-config"><div class="skeleton" style="height:300px"></div></div>
      <div class="section" style="margin-top:16px">
        <div class="card-title">System Health</div>
        <div id="settings-health" class="card"><div class="skeleton" style="height:100px"></div></div>
      </div>
      <div class="section" style="margin-top:16px">
        <div class="card-title">Export Data</div>
        <div class="card"><a href="/api/monitoring/export/data" class="tf-btn active" style="display:inline-block;padding:8px 16px;text-decoration:none">Download CSV Export</a></div>
      </div>
    `;
    this._fetchConfig();
    this._fetchHealth();
  }
  async _fetchConfig() {
    try {
      const res = await this.db.fetch('/api/settings');
      const el = document.getElementById('settings-config');
      if (!el) return;
      const cfg = res.data || {};
      el.innerHTML = `<div class="card-title">System Configuration</div><pre style="background:var(--colors-background-primary);padding:12px;border-radius:var(--radius-sm);font-family:var(--typography-family-monospace);font-size:0.8rem;overflow-x:auto;color:var(--colors-text-secondary);max-height:400px;overflow-y:auto">${JSON.stringify(cfg, null, 2)}</pre>`;
    } catch (e) { const el = document.getElementById('settings-config'); if (el) el.innerHTML = '<p style="color:var(--colors-text-tertiary)">Could not load configuration.</p>'; }
  }
  async _fetchHealth() {
    try {
      const res = await this.db.fetch('/api/monitoring/system-health');
      const el = document.getElementById('settings-health');
      if (!el) return;
      const d = res.data || {};
      const comps = d.health_status || [];
      el.innerHTML = `<table class="data-table"><thead><tr><th>Component</th><th>Status</th><th>Response</th><th>Errors</th><th>Updated</th></tr></thead><tbody>${comps.map(c => `<tr><td>${c.component}</td><td><span class="badge badge-${c.status === 'healthy' ? 'favored' : 'avoid'}">${c.status}</span></td><td>${c.response_time != null ? c.response_time.toFixed(0) + 'ms' : '--'}</td><td>${c.error_count || 0}</td><td style="font-size:0.75rem">${c.timestamp || '--'}</td></tr>`).join('')}</tbody></table>`;
    } catch (e) { const el = document.getElementById('settings-health'); if (el) el.innerHTML = '<p style="color:var(--colors-text-tertiary)">Health data unavailable.</p>'; }
  }
  destroy() {}
}
