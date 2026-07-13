export class Sidebar {
  constructor(containerId) {
    this.container = document.getElementById(containerId);
    this.navItems = [
      { id: 'overview', icon: 'fa-desktop', label: 'Live Dashboard' },
      { id: 'trading', icon: 'fa-exchange-alt', label: 'Paper Trading' },
      { id: 'validation', icon: 'fa-check-double', label: 'Validation' },
      { id: 'forensics', icon: 'fa-search', label: 'Signal Forensics' },
      { id: 'backtest', icon: 'fa-history', label: 'Backtesting' },
      { id: 'intelligence', icon: 'fa-rocket', label: 'Intelligence' },
      { id: 'agents', icon: 'fa-users', label: 'Agent Mgmt' },
      { id: 'settings', icon: 'fa-cog', label: 'Settings' },
      { id: 'reports', icon: 'fa-file-alt', label: 'Reports' },
    ];
  }

  render() {
    const currentRoute = (window.location.hash || '#overview').slice(1).split('/')[0];
    this.container.innerHTML = `
      <div class="sidebar-header">
        <div class="sidebar-logo">F</div>
        <span class="sidebar-title">FinSight AI</span>
      </div>
      <nav class="sidebar-nav" role="navigation">
        ${this.navItems.map((item) => `
          <a class="nav-item${currentRoute === item.id ? ' active' : ''}"
             href="#${item.id}" data-route="${item.id}">
            <i class="fas ${item.icon}"></i>
            <span class="nav-text">${item.label}</span>
          </a>
        `).join('')}
      </nav>
    `;
  }
}
