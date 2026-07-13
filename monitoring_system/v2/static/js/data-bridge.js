export class DataBridge {
  constructor() {
    this.socket = null;
    this.subscribers = new Map();
    this.cache = new Map();
    this.connected = false;
    this.statusCallbacks = [];
  }

  connect() {
    return new Promise((resolve) => {
      try {
        if (typeof io === 'undefined') {
          console.warn('Socket.IO library not loaded — running in REST-only mode');
          this._notifyStatus(false);
          resolve();
          return;
        }
        this.socket = io({ transports: ['websocket', 'polling'], reconnection: true, reconnectionAttempts: 10, reconnectionDelay: 2000 });
        let resolved = false;
        const safeResolve = () => { if (!resolved) { resolved = true; resolve(); } };
        this.socket.on('connect', () => {
          this.connected = true;
          this._notifyStatus(true);
          safeResolve();
        });
        this.socket.on('disconnect', () => {
          this.connected = false;
          this._notifyStatus(false);
        });
        this.socket.on('connect_error', () => {
          this.connected = false;
          this._notifyStatus(false);
          safeResolve();
        });
        this.socket.on('metric', (data) => {
          if (data && data.data) {
            this.cache.set('metric:' + data.data.name, data.data);
            this._notify('metric', data.data);
            this._notify('metric:' + data.data.name, data.data);
          }
        });
        this.socket.on('alert', (data) => {
          this.cache.set('alert:' + data.id, data);
          this._notify('alert', data);
        });
        this.socket.on('trade_executed', (data) => {
          this.cache.set('trade_executed', data);
          this._notify('trade_executed', data);
        });
        this.socket.on('connected', (data) => {
          this._notify('connected', data);
        });
        setTimeout(safeResolve, 5000);
      } catch (e) {
        console.warn('Socket.IO failed:', e);
        this._notifyStatus(false);
        resolve();
      }
    });
  }

  onStatus(cb) {
    this.statusCallbacks.push(cb);
    cb(this.connected);
  }

  _notifyStatus(connected) {
    this.statusCallbacks.forEach((cb) => cb(connected));
  }

  subscribe(event, callback) {
    if (!this.subscribers.has(event)) {
      this.subscribers.set(event, []);
    }
    this.subscribers.get(event).push(callback);
    if (this.cache.has(event)) {
      callback(this.cache.get(event));
    }
  }

  unsubscribe(event, callback) {
    const cbs = this.subscribers.get(event) || [];
    const idx = cbs.indexOf(callback);
    if (idx > -1) cbs.splice(idx, 1);
  }

  _notify(event, data) {
    const cbs = this.subscribers.get(event) || [];
    cbs.forEach((cb) => {
      try { cb(data); } catch (e) { console.error('Subscriber error:', e); }
    });
  }

  async fetch(endpoint) {
    const res = await fetch(endpoint);
    if (!res.ok) throw new Error('HTTP ' + res.status);
    return res.json();
  }

  getCached(key) {
    return this.cache.get(key);
  }

  destroy() {
    if (this.socket) this.socket.disconnect();
  }
}
