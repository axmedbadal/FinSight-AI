export class ReportsView {
  constructor(container, db) { this.container = container; this.db = db; }
  render() {
    this.container.innerHTML = `
      <div class="section"><div class="section-title"><i class="fas fa-file-alt"></i> Reports</div></div>
      <div id="reports-list" class="card"><div class="skeleton" style="height:300px"></div></div>
    `;
    this._fetch();
  }
  async _fetch() {
    try {
      const res = await this.db.fetch('/api/reports/list');
      const el = document.getElementById('reports-list');
      if (!el) return;
      const files = res.files || [];
      if (!files.length) { el.innerHTML = '<div class="card-title">Available Reports</div><p style="color:var(--colors-text-tertiary)">No reports found. Run a backtest or generate a report to see files here.</p>'; return; }
      el.innerHTML = `<div class="card-title">Available Reports (${files.length})</div><table class="data-table"><thead><tr><th>Name</th><th>Size</th><th>Modified</th><th>Action</th></tr></thead><tbody>${files.map(f => `<tr><td>${f.name}</td><td>${(f.size / 1024).toFixed(1)} KB</td><td style="font-size:0.75rem">${new Date(f.modified * 1000).toLocaleString()}</td><td><a href="/${f.path}" target="_blank" class="tf-btn active" style="text-decoration:none;font-size:0.75rem;padding:4px 10px">Open</a></td></tr>`).join('')}</tbody></table>`;
    } catch (e) { const el = document.getElementById('reports-list'); if (el) el.innerHTML = '<p style="color:var(--colors-text-tertiary)">Could not load reports.</p>'; }
  }
  destroy() {}
}
