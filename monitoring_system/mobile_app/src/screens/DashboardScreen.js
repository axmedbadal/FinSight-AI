import React, { useState, useEffect } from 'react';
import {
  View,
  Text,
  ScrollView,
  StyleSheet,
  TouchableOpacity,
  RefreshControl,
  Alert
} from 'react-native';
import Icon from 'react-native-vector-icons/MaterialIcons';
import LinearGradient from 'react-native-linear-gradient';

const DashboardScreen = ({ navigation }) => {
  const [metrics, setMetrics] = useState({
    systemHealth: 'Loading...',
    activeAlerts: 0,
    portfolioValue: 0,
    modelAccuracy: 0
  });
  const [refreshing, setRefreshing] = useState(false);

  useEffect(() => {
    loadDashboardData();
    const interval = setInterval(loadDashboardData, 30000); // Update every 30 seconds
    return () => clearInterval(interval);
  }, []);

  const loadDashboardData = async () => {
    try {
      const response = await fetch('http://localhost:5000/api/monitoring/summary');
      const data = await response.json();
      
      if (data.success) {
        setMetrics({
          systemHealth: 'Good',
          activeAlerts: data.data.alert_summary?.critical || 0,
          portfolioValue: data.data.risk_metrics?.portfolio_value || 0,
          modelAccuracy: data.data.performance_metrics?.accuracy || 0
        });
      }
    } catch (error) {
      console.error('Error loading dashboard data:', error);
    }
  };

  const onRefresh = () => {
    setRefreshing(true);
    loadDashboardData().finally(() => setRefreshing(false));
  };

  const MetricCard = ({ title, value, icon, color, onPress }) => (
    <TouchableOpacity style={[styles.metricCard, { borderLeftColor: color }]} onPress={onPress}>
      <View style={styles.metricContent}>
        <View style={styles.metricHeader}>
          <Icon name={icon} size={24} color={color} />
          <Text style={styles.metricTitle}>{title}</Text>
        </View>
        <Text style={[styles.metricValue, { color }]}>{value}</Text>
      </View>
    </TouchableOpacity>
  );

  return (
    <ScrollView
      style={styles.container}
      refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} />}
    >
      <LinearGradient colors={['#1976D2', '#42A5F5']} style={styles.header}>
        <Text style={styles.headerTitle}>FinSight AI Monitoring</Text>
        <Text style={styles.headerSubtitle}>Real-time System Overview</Text>
      </LinearGradient>

      <View style={styles.metricsGrid}>
        <MetricCard
          title="System Health"
          value={metrics.systemHealth}
          icon="health-and-safety"
          color="#4CAF50"
          onPress={() => navigation.navigate('Charts', { type: 'system' })}
        />
        
        <MetricCard
          title="Active Alerts"
          value={metrics.activeAlerts.toString()}
          icon="notifications"
          color={metrics.activeAlerts > 0 ? '#FF5722' : '#4CAF50'}
          onPress={() => navigation.navigate('Alerts')}
        />
        
        <MetricCard
          title="Portfolio Value"
          value={`$${metrics.portfolioValue.toLocaleString()}`}
          icon="account-balance-wallet"
          color="#2196F3"
          onPress={() => navigation.navigate('Charts', { type: 'risk' })}
        />
        
        <MetricCard
          title="Model Accuracy"
          value={`${(metrics.modelAccuracy * 100).toFixed(1)}%`}
          icon="psychology"
          color="#9C27B0"
          onPress={() => navigation.navigate('Charts', { type: 'performance' })}
        />
      </View>

      <View style={styles.quickActions}>
        <Text style={styles.sectionTitle}>Quick Actions</Text>
        
        <View style={styles.actionsGrid}>
          <TouchableOpacity style={styles.actionButton} onPress={() => navigation.navigate('Alerts')}>
            <Icon name="notifications" size={24} color="#1976D2" />
            <Text style={styles.actionText}>View Alerts</Text>
          </TouchableOpacity>
          
          <TouchableOpacity style={styles.actionButton} onPress={() => navigation.navigate('Charts')}>
            <Icon name="assessment" size={24} color="#1976D2" />
            <Text style={styles.actionText}>Analytics</Text>
          </TouchableOpacity>
          
          <TouchableOpacity style={styles.actionButton} onPress={() => navigation.navigate('Settings')}>
            <Icon name="settings" size={24} color="#1976D2" />
            <Text style={styles.actionText}>Settings</Text>
          </TouchableOpacity>
        </View>
      </View>
    </ScrollView>
  );
};

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: '#f5f5f5',
  },
  header: {
    padding: 20,
    paddingTop: 40,
  },
  headerTitle: {
    fontSize: 24,
    fontWeight: 'bold',
    color: '#fff',
  },
  headerSubtitle: {
    fontSize: 16,
    color: '#fff',
    opacity: 0.9,
    marginTop: 5,
  },
  metricsGrid: {
    padding: 15,
  },
  metricCard: {
    backgroundColor: '#fff',
    marginVertical: 5,
    padding: 15,
    borderRadius: 8,
    borderLeftWidth: 4,
    elevation: 2,
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 1 },
    shadowOpacity: 0.2,
    shadowRadius: 1.5,
  },
  metricContent: {
    flex: 1,
  },
  metricHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    marginBottom: 8,
  },
  metricTitle: {
    fontSize: 14,
    color: '#666',
    marginLeft: 8,
    flex: 1,
  },
  metricValue: {
    fontSize: 20,
    fontWeight: 'bold',
  },
  quickActions: {
    padding: 15,
  },
  sectionTitle: {
    fontSize: 18,
    fontWeight: 'bold',
    marginBottom: 15,
    color: '#333',
  },
  actionsGrid: {
    flexDirection: 'row',
    justifyContent: 'space-around',
  },
  actionButton: {
    backgroundColor: '#fff',
    padding: 15,
    borderRadius: 8,
    alignItems: 'center',
    minWidth: 80,
    elevation: 2,
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 1 },
    shadowOpacity: 0.2,
    shadowRadius: 1.5,
  },
  actionText: {
    marginTop: 8,
    fontSize: 12,
    color: '#333',
    textAlign: 'center',
  },
});

export default DashboardScreen;