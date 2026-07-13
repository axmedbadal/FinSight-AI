export class MetricCard {
  constructor(config) {
    this.config = config;
    this.element = null;
  }

  render() {
    const div = document.createElement('div');
    div.className = 'metric-card card';
    div.innerHTML = `
      <div class="metric-label">${this.config.label || '--'}</div>
      <div class="metric-value">--</div>
      <div class="metric-footer">
        <span class="footer-label">${this.config.footerLabel || ''}</span>
        <span class="footer-value">${this.config.footerValue || '--'}</span>
      </div>
    `;
    if (this.config.container) {
      this.config.container.appendChild(div);
    }
    this.element = div;
    return div;
  }

  update(data) {
    if (!this.element || !data) return;
    const valueEl = this.element.querySelector('.metric-value');
    const fvEl = this.element.querySelector('.footer-value');
    if (valueEl) {
      const v = this.config.formatValue ? this.config.formatValue(data) : (data[this.config.valueKey] || '--');
      valueEl.textContent = v;
      if (this.config.semanticClass) {
        valueEl.className = 'metric-value ' + this.config.semanticClass(data);
      }
    }
    if (fvEl && this.config.footerValueKey) {
      fvEl.textContent = this.config.formatFooter ? this.config.formatFooter(data) : (data[this.config.footerValueKey] || '--');
    }
  }

  destroy() {
    if (this.element && this.element.parentNode) {
      this.element.remove();
    }
    this.element = null;
  }
}
