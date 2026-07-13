export class Header {
  constructor(containerId, app) {
    this.container = document.getElementById(containerId);
    this.app = app;
    this.symbols = ['SOLUSDT', 'XRPUSDT', 'SUIUSDT', 'DOTUSDT', 'ADAUSDT', 'XLMUSDT'];
    this.activeSymbol = 'SOLUSDT';
    this.timeframes = ['5m', '15m', '1h', '4h', '1d'];
    this.activeTF = '1h';
  }

  render() {
    this.container.innerHTML = `
      <div class="header-left">
        <h1 class="header-title">FinSight AI</h1>
        <div class="watchlist-pills">
          ${this.symbols.map((s) => `
            <button class="watchlist-pill${s === this.activeSymbol ? ' active' : ''}" data-symbol="${s}">${s.replace('USDT', '')}</button>
          `).join('')}
        </div>
        <div class="tf-group">
          ${this.timeframes.map((tf) => `
            <button class="tf-btn${tf === this.activeTF ? ' active' : ''}" data-tf="${tf}">${tf}</button>
          `).join('')}
        </div>
      </div>
      <div class="header-right">
        <div class="socket-status">
          <span class="socket-indicator" id="socket-indicator"></span>
          <span id="socket-label">Connecting...</span>
        </div>
        <button class="theme-toggle" id="theme-toggle">
          <i class="fas fa-moon"></i> Dark
        </button>
        <span class="market-time" id="market-time"></span>
      </div>
    `;
    this._bindEvents();
    this._startClock();
    if (this.app.dataBridge) {
      this.app.dataBridge.onStatus((connected) => {
        const dot = document.getElementById('socket-indicator');
        const label = document.getElementById('socket-label');
        if (dot) dot.classList.toggle('connected', connected);
        if (label) label.textContent = connected ? 'Connected' : 'Disconnected';
      });
    }
  }

  _bindEvents() {
    this.container.querySelectorAll('.watchlist-pill').forEach((btn) => {
      btn.addEventListener('click', () => {
        this.activeSymbol = btn.dataset.symbol;
        this.container.querySelectorAll('.watchlist-pill').forEach((b) => b.classList.remove('active'));
        btn.classList.add('active');
        if (window.location.hash.startsWith('#asset/')) {
          window.location.hash = 'asset/' + this.activeSymbol;
        }
      });
    });
    this.container.querySelectorAll('.tf-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        this.activeTF = btn.dataset.tf;
        this.container.querySelectorAll('.tf-btn').forEach((b) => b.classList.remove('active'));
        btn.classList.add('active');
      });
    });
    const toggle = document.getElementById('theme-toggle');
    if (toggle) {
      toggle.addEventListener('click', () => {
        const newMode = this.app.theme === 'dark' ? 'light' : 'dark';
        this.app.setTheme(newMode);
        toggle.innerHTML = newMode === 'dark' ? '<i class="fas fa-moon"></i> Dark' : '<i class="fas fa-sun"></i> Light';
      });
    }
  }

  _startClock() {
    const tick = () => {
      const el = document.getElementById('market-time');
      if (el) el.textContent = new Date().toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit', second: '2-digit' });
    };
    tick();
    setInterval(tick, 1000);
  }
}
