import { DataBridge } from './data-bridge.js';
import { Router } from './router.js';
import { Sidebar } from './components/Sidebar.js';
import { Header } from './components/Header.js';

class FinSightApp {
  constructor() {
    this.theme = 'dark';
    this.dataBridge = new DataBridge();
    this.router = new Router(this);
    this.components = {};
  }

  async init() {
    this.mountShell();
    this.components.sidebar = new Sidebar('sidebar');
    this.components.sidebar.render();
    this.components.header = new Header('header', this);
    this.components.header.render();
    await this.dataBridge.connect();
    const hash = window.location.hash.slice(1) || 'overview';
    if (hash.startsWith('asset/')) {
      this.router.navigate('asset', { symbol: hash.split('/')[1] });
    } else {
      this.router.navigate(hash);
    }
    window.addEventListener('hashchange', () => {
      const h = window.location.hash.slice(1);
      if (h.startsWith('asset/')) {
        this.router.navigate('asset', { symbol: h.split('/')[1] });
      } else {
        this.router.navigate(h || 'overview');
      }
    });
    console.log('FinSight AI v2 initialized');
  }

  mountShell() {
    document.getElementById('app').innerHTML = `
      <div class="app-shell">
        <aside id="sidebar" class="sidebar"></aside>
        <main class="main-area">
          <header id="header" class="header"></header>
          <div id="content"></div>
        </main>
      </div>
    `;
  }

  setTheme(mode) {
    this.theme = mode;
    document.documentElement.setAttribute('data-theme', mode);
  }
}

window.app = new FinSightApp();
document.addEventListener('DOMContentLoaded', () => window.app.init());
