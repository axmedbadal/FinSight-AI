export class Router {
  constructor(app) {
    this.app = app;
    this.currentView = null;
    this.container = document.getElementById('content');
  }

  async navigate(route, params = {}) {
    if (this.currentView && typeof this.currentView.destroy === 'function') {
      this.currentView.destroy();
    }
    this.container.innerHTML = '';

    const views = {
      overview: () => import('../views/OverviewView.js'),
      signals: () => import('../views/SignalsView.js'),
      forensics: () => import('../views/ForensicsView.js'),
      backtest: () => import('../views/BacktestView.js'),
      intelligence: () => import('../views/IntelligenceView.js'),
      agents: () => import('../views/AgentsView.js'),
      settings: () => import('../views/SettingsView.js'),
      reports: () => import('../views/ReportsView.js'),
      trading: () => import('../views/TradingView.js'),
      validation: () => import('../views/ValidationView.js'),
    };

    const loader = views[route];
    if (!loader) {
      this.container.innerHTML = '<div class="card"><div class="card-title">Page Not Found</div><p>Route "' + route + '" does not exist.</p></div>';
      this.currentView = null;
      return;
    }

    try {
      const mod = await loader();
      const ViewClass = Object.values(mod)[0];
      this.currentView = new ViewClass(this.container, this.app.dataBridge, params);
      this.currentView.render();
    } catch (e) {
      console.error('Route error:', e);
      this.container.innerHTML = '<div class="card"><div class="card-title">Error</div><p>Failed to load: ' + e.message + '</p></div>';
    }
  }
}
