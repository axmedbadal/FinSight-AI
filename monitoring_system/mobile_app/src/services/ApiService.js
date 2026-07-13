import AsyncStorage from '@react-native-async-storage/async-storage';

class ApiService {
  constructor() {
    this.baseURL = 'http://localhost:5000/api';
    this.wsURL = 'ws://localhost:5000';
    this.ws = null;
    this.listeners = [];
  }

  async getHeaders() {
    const token = await AsyncStorage.getItem('auth_token');
    return {
      'Content-Type': 'application/json',
      ...(token && { 'Authorization': `Bearer ${token}` })
    };
  }

  async request(endpoint, options = {}) {
    try {
      const url = `${this.baseURL}${endpoint}`;
      const headers = await this.getHeaders();
      
      const response = await fetch(url, {
        ...options,
        headers: {
          ...headers,
          ...options.headers,
        },
      });

      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
      }

      return await response.json();
    } catch (error) {
      console.error('API request failed:', error);
      throw error;
    }
  }

  // Monitoring API methods
  async getMonitoringSummary() {
    return this.request('/monitoring/summary');
  }

  async getMetrics(params = {}) {
    const queryString = new URLSearchParams(params).toString();
    return this.request(`/monitoring/metrics?${queryString}`);
  }

  async getAlerts(params = {}) {
    const queryString = new URLSearchParams(params).toString();
    return this.request(`/monitoring/alerts?${queryString}`);
  }

  async acknowledgeAlert(alertId, acknowledgedBy = 'mobile_app') {
    return this.request(`/monitoring/alerts/${alertId}/acknowledge`, {
      method: 'POST',
      body: JSON.stringify({ acknowledged_by: acknowledgedBy })
    });
  }

  async resolveAlert(alertId, resolvedBy = 'mobile_app') {
    return this.request(`/monitoring/alerts/${alertId}/resolve`, {
      method: 'POST',
      body: JSON.stringify({ resolved_by: resolvedBy })
    });
  }

  async getSystemHealth() {
    return this.request('/monitoring/system/health');
  }

  async getPerformanceMetrics(params = {}) {
    const queryString = new URLSearchParams(params).toString();
    return this.request(`/monitoring/performance?${queryString}`);
  }

  async getRiskMetrics(params = {}) {
    const queryString = new URLSearchParams(params).toString();
    return this.request(`/monitoring/risk?${queryString}`);
  }

  async getSignalMetrics(params = {}) {
    const queryString = new URLSearchParams(params).toString();
    return this.request(`/monitoring/signals?${queryString}`);
  }

  async getConfig() {
    return this.request('/monitoring/config');
  }

  async updateConfig(config) {
    return this.request('/monitoring/config', {
      method: 'POST',
      body: JSON.stringify(config)
    });
  }

  // WebSocket methods
  connectWebSocket() {
    if (this.ws) {
      this.ws.close();
    }

    this.ws = new WebSocket(this.wsURL);

    this.ws.onopen = () => {
      console.log('WebSocket connected');
    };

    this.ws.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data);
        this.notifyListeners(data);
      } catch (error) {
        console.error('Error parsing WebSocket message:', error);
      }
    };

    this.ws.onclose = () => {
      console.log('WebSocket disconnected');
      // Attempt to reconnect after 5 seconds
      setTimeout(() => this.connectWebSocket(), 5000);
    };

    this.ws.onerror = (error) => {
      console.error('WebSocket error:', error);
    };
  }

  disconnectWebSocket() {
    if (this.ws) {
      this.ws.close();
      this.ws = null;
    }
  }

  addListener(callback) {
    this.listeners.push(callback);
  }

  removeListener(callback) {
    const index = this.listeners.indexOf(callback);
    if (index > -1) {
      this.listeners.splice(index, 1);
    }
  }

  notifyListeners(data) {
    this.listeners.forEach(callback => {
      try {
        callback(data);
      } catch (error) {
        console.error('Error in WebSocket listener:', error);
      }
    });
  }
}

export default new ApiService();