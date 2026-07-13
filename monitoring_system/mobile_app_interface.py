"""
Mobile App Interface for Real-Time Monitoring
Provides React Native components for mobile monitoring
"""

import json
import os
from datetime import datetime
from pathlib import Path

class MobileAppInterface:
    """Generates mobile app components for monitoring dashboard"""
    
    def __init__(self, output_dir: str = "./monitoring_system/mobile_app"):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
    
    def generate_app_files(self):
        """Generate all mobile app files"""
        self.generate_package_json()
        self.generate_main_app()
        self.generate_navigation()
        self.generate_screens()
        self.generate_components()
        self.generate_services()
        self.generate_styles()
        self.generate_config()
    
    def generate_package_json(self):
        """Generate package.json for React Native"""
        package_json = {
            "name": "finsight-monitoring",
            "version": "1.0.0",
            "description": "FinSight AI Real-Time Monitoring Mobile App",
            "main": "index.js",
            "scripts": {
                "android": "react-native run-android",
                "ios": "react-native run-ios",
                "start": "react-native start",
                "test": "jest",
                "lint": "eslint ."
            },
            "dependencies": {
                "react": "18.2.0",
                "react-native": "0.72.6",
                "@react-navigation/native": "^6.1.7",
                "@react-navigation/stack": "^6.3.17",
                "@react-navigation/bottom-tabs": "^6.5.8",
                "react-native-screens": "^3.22.0",
                "react-native-safe-area-context": "^4.6.3",
                "react-native-gesture-handler": "^2.12.0",
                "react-native-vector-icons": "^9.2.0",
                "react-native-chart-kit": "^6.12.0",
                "react-native-svg": "^13.9.0",
                "react-native-linear-gradient": "^2.8.2",
                "react-native-push-notification": "^8.1.1",
                "@react-native-async-storage/async-storage": "^1.19.1",
                "react-native-socket.io-client": "^2.0.0"
            },
            "devDependencies": {
                "@babel/core": "^7.20.0",
                "@babel/preset-env": "^7.20.0",
                "@babel/runtime": "^7.20.0",
                "@react-native/eslint-config": "^0.72.1",
                "@react-native/metro-config": "^0.72.9",
                "@tsconfig/react-native": "^3.0.0",
                "@types/react": "^18.0.24",
                "@types/react-test-renderer": "^18.0.0",
                "babel-jest": "^29.2.1",
                "eslint": "^8.19.0",
                "jest": "^29.2.1",
                "metro-react-native-babel-preset": "0.76.7",
                "prettier": "^2.4.1",
                "react-test-renderer": "18.2.0",
                "typescript": "4.8.4"
            },
            "jest": {
                "preset": "react-native"
            }
        }
        
        with open(self.output_dir / "package.json", "w") as f:
            json.dump(package_json, f, indent=2)
    
    def generate_main_app(self):
        """Generate main App.js file"""
        app_js = '''import React, { useState, useEffect } from 'react';
import {
  SafeAreaView,
  ScrollView,
  StatusBar,
  StyleSheet,
  Text,
  TouchableOpacity,
  View,
  Alert
} from 'react-native';

import { NavigationContainer } from '@react-navigation/native';
import { createBottomTabNavigator } from '@react-navigation/bottom-tabs';
import Icon from 'react-native-vector-icons/MaterialIcons';

import DashboardScreen from './src/screens/DashboardScreen';
import AlertsScreen from './src/screens/AlertsScreen';
import SettingsScreen from './src/screens/SettingsScreen';
import ChartsScreen from './src/screens/ChartsScreen';

const Tab = createBottomTabNavigator();

const App = () => {
  const [connectionStatus, setConnectionStatus] = useState('disconnected');
  const [notifications, setNotifications] = useState([]);

  useEffect(() => {
    // Initialize connection to monitoring API
    initializeConnection();
    
    // Set up push notifications
    setupNotifications();
    
    // Set up periodic status updates
    const statusInterval = setInterval(() => {
      checkConnectionStatus();
    }, 30000); // Check every 30 seconds

    return () => {
      clearInterval(statusInterval);
    };
  }, []);

  const initializeConnection = () => {
    // Connect to WebSocket for real-time updates
    // This would connect to the monitoring API
    setConnectionStatus('connected');
  };

  const checkConnectionStatus = async () => {
    try {
      // Ping monitoring API
      const response = await fetch('http://localhost:5000/api/monitoring/summary');
      if (response.ok) {
        setConnectionStatus('connected');
      } else {
        setConnectionStatus('error');
      }
    } catch (error) {
      setConnectionStatus('disconnected');
    }
  };

  const setupNotifications = () => {
    // Set up push notifications for alerts
    // This would configure push notification service
  };

  const renderConnectionIndicator = () => {
    const getIcon = () => {
      switch (connectionStatus) {
        case 'connected': return 'wifi';
        case 'disconnected': return 'wifi-off';
        case 'error': return 'error';
        default: return 'wifi';
      }
    };

    const getColor = () => {
      switch (connectionStatus) {
        case 'connected': return '#4CAF50';
        case 'disconnected': return '#FF9800';
        case 'error': return '#F44336';
        default: return '#FF9800';
      }
    };

    return (
      <View style={styles.connectionIndicator}>
        <Icon name={getIcon()} size={20} color={getColor()} />
        <Text style={[styles.connectionText, { color: getColor() }]}>
          {connectionStatus}
        </Text>
      </View>
    );
  };

  return (
    <SafeAreaView style={styles.container}>
      <StatusBar barStyle="light-content" backgroundColor="#1976D2" />
      
      <NavigationContainer>
        <Tab.Navigator
          screenOptions={({ route }) => ({
            tabBarIcon: ({ focused, color, size }) => {
              let iconName;
              
              if (route.name === 'Dashboard') {
                iconName = 'dashboard';
              } else if (route.name === 'Alerts') {
                iconName = 'notifications';
              } else if (route.name === 'Charts') {
                iconName = 'assessment';
              } else if (route.name === 'Settings') {
                iconName = 'settings';
              }
              
              return <Icon name={iconName} size={size} color={color} />;
            },
            tabBarActiveTintColor: '#1976D2',
            tabBarInactiveTintColor: 'gray',
            headerStyle: {
              backgroundColor: '#1976D2',
            },
            headerTintColor: '#fff',
            headerTitle: 'FinSight AI Monitor',
            headerRight: renderConnectionIndicator,
          })}
        >
          <Tab.Screen name="Dashboard" component={DashboardScreen} />
          <Tab.Screen name="Alerts" component={AlertsScreen} />
          <Tab.Screen name="Charts" component={ChartsScreen} />
          <Tab.Screen name="Settings" component={SettingsScreen} />
        </Tab.Navigator>
      </NavigationContainer>
    </SafeAreaView>
  );
};

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: '#f5f5f5',
  },
  connectionIndicator: {
    flexDirection: 'row',
    alignItems: 'center',
    marginRight: 16,
  },
  connectionText: {
    fontSize: 12,
    marginLeft: 4,
    textTransform: 'capitalize',
  },
});

export default App;'''
        
        with open(self.output_dir / "App.js", "w") as f:
            f.write(app_js)
    
    def generate_navigation(self):
        """Generate navigation configurations"""
        navigation_dir = self.output_dir / "src" / "navigation"
        navigation_dir.mkdir(parents=True, exist_ok=True)
        
        nav_index = '''import React from 'react';
import { createStackNavigator } from '@react-navigation/stack';
import { createBottomTabNavigator } from '@react-navigation/bottom-tabs';

import DashboardScreen from '../screens/DashboardScreen';
import AlertsScreen from '../screens/AlertsScreen';
import ChartsScreen from '../screens/ChartsScreen';
import SettingsScreen from '../screens/SettingsScreen';
import AlertDetailScreen from '../screens/AlertDetailScreen';

const Stack = createStackNavigator();
const Tab = createBottomTabNavigator();

export const MainTabs = () => {
  return (
    <Tab.Navigator
      screenOptions={{
        tabBarActiveTintColor: '#1976D2',
        tabBarInactiveTintColor: 'gray',
      }}
    >
      <Tab.Screen 
        name="Dashboard" 
        component={DashboardScreen}
        options={{ title: 'Overview' }}
      />
      <Tab.Screen 
        name="Alerts" 
        component={AlertsScreen}
        options={{ title: 'Alerts' }}
      />
      <Tab.Screen 
        name="Charts" 
        component={ChartsScreen}
        options={{ title: 'Analytics' }}
      />
      <Tab.Screen 
        name="Settings" 
        component={SettingsScreen}
        options={{ title: 'Settings' }}
      />
    </Tab.Navigator>
  );
};

export const RootNavigator = () => {
  return (
    <Stack.Navigator>
      <Stack.Screen 
        name="Main" 
        component={MainTabs}
        options={{ headerShown: false }}
      />
      <Stack.Screen 
        name="AlertDetail" 
        component={AlertDetailScreen}
        options={{ title: 'Alert Details' }}
      />
    </Stack.Navigator>
  );
};'''
        
        with open(navigation_dir / "index.js", "w") as f:
            f.write(nav_index)
    
    def generate_screens(self):
        """Generate screen components"""
        screens_dir = self.output_dir / "src" / "screens"
        screens_dir.mkdir(parents=True, exist_ok=True)
        
        # Dashboard Screen
        dashboard = '''import React, { useState, useEffect } from 'react';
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

export default DashboardScreen;'''
        
        with open(screens_dir / "DashboardScreen.js", "w") as f:
            f.write(dashboard)
        
        # Alerts Screen
        alerts = '''import React, { useState, useEffect } from 'react';
import {
  View,
  Text,
  ScrollView,
  StyleSheet,
  TouchableOpacity,
  RefreshControl,
  Alert,
  FlatList
} from 'react-native';
import Icon from 'react-native-vector-icons/MaterialIcons';

const AlertsScreen = ({ navigation }) => {
  const [alerts, setAlerts] = useState([]);
  const [refreshing, setRefreshing] = useState(false);

  useEffect(() => {
    loadAlerts();
    const interval = setInterval(loadAlerts, 15000); // Update every 15 seconds
    return () => clearInterval(interval);
  }, []);

  const loadAlerts = async () => {
    try {
      const response = await fetch('http://localhost:5000/api/monitoring/alerts?limit=50');
      const data = await response.json();
      
      if (data.success) {
        setAlerts(data.data);
      }
    } catch (error) {
      console.error('Error loading alerts:', error);
    }
  };

  const onRefresh = () => {
    setRefreshing(true);
    loadAlerts().finally(() => setRefreshing(false));
  };

  const getSeverityColor = (severity) => {
    switch (severity) {
      case 'critical': return '#F44336';
      case 'warning': return '#FF9800';
      default: return '#4CAF50';
    }
  };

  const getSeverityIcon = (severity) => {
    switch (severity) {
      case 'critical': return 'error';
      case 'warning': return 'warning';
      default: return 'info';
    }
  };

  const acknowledgeAlert = async (alertId) => {
    try {
      const response = await fetch(
        `http://localhost:5000/api/monitoring/alerts/${alertId}/acknowledge`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ acknowledged_by: 'mobile_app' })
        }
      );
      
      if (response.ok) {
        loadAlerts();
        Alert.alert('Success', 'Alert acknowledged');
      }
    } catch (error) {
      console.error('Error acknowledging alert:', error);
    }
  };

  const renderAlert = ({ item }) => (
    <TouchableOpacity 
      style={styles.alertCard}
      onPress={() => navigation.navigate('AlertDetail', { alert: item })}
    >
      <View style={styles.alertHeader}>
        <Icon 
          name={getSeverityIcon(item.severity)} 
          size={20} 
          color={getSeverityColor(item.severity)} 
        />
        <Text style={styles.alertCategory}>{item.category}</Text>
        <View style={[styles.severityBadge, { backgroundColor: getSeverityColor(item.severity) }]}>
          <Text style={styles.severityText}>{item.severity.toUpperCase()}</Text>
        </View>
      </View>
      
      <Text style={styles.alertTitle}>{item.title}</Text>
      <Text style={styles.alertDescription} numberOfLines={2}>
        {item.description}
      </Text>
      
      <View style={styles.alertFooter}>
        <Text style={styles.alertTime}>
          {new Date(item.timestamp).toLocaleString()}
        </Text>
        {!item.acknowledged && (
          <TouchableOpacity
            style={styles.acknowledgeButton}
            onPress={() => acknowledgeAlert(item.id)}
          >
            <Text style={styles.acknowledgeText}>Acknowledge</Text>
          </TouchableOpacity>
        )}
        {item.acknowledged && (
          <View style={styles.acknowledgedBadge}>
            <Icon name="check-circle" size={16} color="#4CAF50" />
            <Text style={styles.acknowledgedText}>Acknowledged</Text>
          </View>
        )}
      </View>
    </TouchableOpacity>
  );

  return (
    <View style={styles.container}>
      <FlatList
        data={alerts}
        renderItem={renderAlert}
        keyExtractor={(item) => item.id}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} />}
        contentContainerStyle={styles.listContainer}
        ListEmptyComponent={
          <View style={styles.emptyContainer}>
            <Icon name="notifications-none" size={64} color="#ccc" />
            <Text style={styles.emptyText}>No alerts found</Text>
          </View>
        }
      />
    </View>
  );
};

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: '#f5f5f5',
  },
  listContainer: {
    padding: 15,
  },
  alertCard: {
    backgroundColor: '#fff',
    marginVertical: 5,
    padding: 15,
    borderRadius: 8,
    elevation: 2,
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 1 },
    shadowOpacity: 0.2,
    shadowRadius: 1.5,
  },
  alertHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    marginBottom: 8,
  },
  alertCategory: {
    fontSize: 12,
    color: '#666',
    marginLeft: 8,
    flex: 1,
    textTransform: 'uppercase',
  },
  severityBadge: {
    paddingHorizontal: 8,
    paddingVertical: 2,
    borderRadius: 12,
  },
  severityText: {
    fontSize: 10,
    fontWeight: 'bold',
    color: '#fff',
  },
  alertTitle: {
    fontSize: 16,
    fontWeight: 'bold',
    color: '#333',
    marginBottom: 8,
  },
  alertDescription: {
    fontSize: 14,
    color: '#666',
    lineHeight: 20,
    marginBottom: 12,
  },
  alertFooter: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
  },
  alertTime: {
    fontSize: 12,
    color: '#999',
  },
  acknowledgeButton: {
    backgroundColor: '#1976D2',
    paddingHorizontal: 12,
    paddingVertical: 6,
    borderRadius: 4,
  },
  acknowledgeText: {
    color: '#fff',
    fontSize: 12,
    fontWeight: 'bold',
  },
  acknowledgedBadge: {
    flexDirection: 'row',
    alignItems: 'center',
  },
  acknowledgedText: {
    fontSize: 12,
    color: '#4CAF50',
    marginLeft: 4,
  },
  emptyContainer: {
    flex: 1,
    justifyContent: 'center',
    alignItems: 'center',
    paddingVertical: 60,
  },
  emptyText: {
    fontSize: 16,
    color: '#ccc',
    marginTop: 16,
  },
});

export default AlertsScreen;'''
        
        with open(screens_dir / "AlertsScreen.js", "w") as f:
            f.write(alerts)
        
        # Charts Screen (simplified)
        charts = '''import React, { useState, useEffect } from 'react';
import {
  View,
  Text,
  ScrollView,
  StyleSheet,
  TouchableOpacity
} from 'react-native';
import { LineChart } from 'react-native-chart-kit';
import Icon from 'react-native-vector-icons/MaterialIcons';

const ChartsScreen = () => {
  const [chartData, setChartData] = useState({
    labels: ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'],
    datasets: [{
      data: [20, 45, 28, 80, 99, 43, 65],
      color: (opacity = 1) => `rgba(25, 118, 210, ${opacity})`,
      strokeWidth: 2
    }]
  });

  const chartConfig = {
    backgroundGradientFrom: '#ffffff',
    backgroundGradientTo: '#ffffff',
    decimalPlaces: 0,
    color: (opacity = 1) => `rgba(25, 118, 210, ${opacity})`,
    labelColor: (opacity = 1) => `rgba(0, 0, 0, ${opacity})`,
    style: {
      borderRadius: 16
    },
    propsForDots: {
      r: '6',
      strokeWidth: '2',
      stroke: '#1976D2'
    }
  };

  return (
    <ScrollView style={styles.container}>
      <View style={styles.header}>
        <Text style={styles.headerTitle}>Analytics & Trends</Text>
        <Text style={styles.headerSubtitle}>Performance visualization</Text>
      </View>

      <View style={styles.chartContainer}>
        <View style={styles.chartHeader}>
          <Icon name="trending-up" size={24} color="#1976D2" />
          <Text style={styles.chartTitle}>System Performance</Text>
        </View>
        <LineChart
          data={chartData}
          width={350}
          height={220}
          chartConfig={chartConfig}
          bezier
          style={styles.chart}
        />
      </View>

      <View style={styles.statsGrid}>
        <View style={styles.statCard}>
          <Text style={styles.statValue}>85%</Text>
          <Text style={styles.statLabel}>Uptime</Text>
        </View>
        <View style={styles.statCard}>
          <Text style={styles.statValue}>1.2s</Text>
          <Text style={styles.statLabel}>Avg Response</Text>
        </View>
        <View style={styles.statCard}>
          <Text style={styles.statValue}>98.5%</Text>
          <Text style={styles.statLabel}>Accuracy</Text>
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
    backgroundColor: '#1976D2',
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
  chartContainer: {
    margin: 15,
    backgroundColor: '#fff',
    borderRadius: 8,
    padding: 15,
    elevation: 2,
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 1 },
    shadowOpacity: 0.2,
    shadowRadius: 1.5,
  },
  chartHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    marginBottom: 15,
  },
  chartTitle: {
    fontSize: 16,
    fontWeight: 'bold',
    marginLeft: 8,
    color: '#333',
  },
  chart: {
    marginVertical: 8,
    borderRadius: 16
  },
  statsGrid: {
    flexDirection: 'row',
    justifyContent: 'space-around',
    paddingHorizontal: 15,
    marginTop: 20,
  },
  statCard: {
    backgroundColor: '#fff',
    padding: 20,
    borderRadius: 8,
    alignItems: 'center',
    minWidth: 80,
    elevation: 2,
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 1 },
    shadowOpacity: 0.2,
    shadowRadius: 1.5,
  },
  statValue: {
    fontSize: 24,
    fontWeight: 'bold',
    color: '#1976D2',
  },
  statLabel: {
    fontSize: 12,
    color: '#666',
    marginTop: 4,
  },
});

export default ChartsScreen;'''
        
        with open(screens_dir / "ChartsScreen.js", "w") as f:
            f.write(charts)
        
        # Settings Screen
        settings = '''import React, { useState } from 'react';
import {
  View,
  Text,
  ScrollView,
  StyleSheet,
  Switch,
  TouchableOpacity,
  Alert
} from 'react-native';
import Icon from 'react-native-vector-icons/MaterialIcons';

const SettingsScreen = ({ navigation }) => {
  const [notifications, setNotifications] = useState(true);
  const [darkMode, setDarkMode] = useState(false);
  const [autoRefresh, setAutoRefresh] = useState(true);
  const [refreshInterval, setRefreshInterval] = useState(30);

  const handleSaveSettings = async () => {
    try {
      // Save settings to API
      const settings = {
        notifications,
        darkMode,
        autoRefresh,
        refreshInterval
      };
      
      const response = await fetch('http://localhost:5000/api/monitoring/config', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ mobile_settings: settings })
      });
      
      if (response.ok) {
        Alert.alert('Success', 'Settings saved successfully');
      }
    } catch (error) {
      Alert.alert('Error', 'Failed to save settings');
    }
  };

  const SettingItem = ({ icon, title, subtitle, value, onValueChange, type = 'switch' }) => (
    <View style={styles.settingItem}>
      <View style={styles.settingContent}>
        <Icon name={icon} size={24} color="#1976D2" />
        <View style={styles.settingText}>
          <Text style={styles.settingTitle}>{title}</Text>
          {subtitle && <Text style={styles.settingSubtitle}>{subtitle}</Text>}
        </View>
      </View>
      {type === 'switch' && (
        <Switch
          value={value}
          onValueChange={onValueChange}
          trackColor={{ false: '#767577', true: '#1976D2' }}
          thumbColor={value ? '#f4f3f4' : '#f4f3f4'}
        />
      )}
      {type === 'button' && (
        <TouchableOpacity style={styles.settingButton}>
          <Text style={styles.settingButtonText}>Configure</Text>
        </TouchableOpacity>
      )}
    </View>
  );

  return (
    <ScrollView style={styles.container}>
      <View style={styles.header}>
        <Text style={styles.headerTitle}>Settings</Text>
        <Text style={styles.headerSubtitle}>App configuration</Text>
      </View>

      <View style={styles.section}>
        <Text style={styles.sectionTitle}>Notifications</Text>
        
        <SettingItem
          icon="notifications"
          title="Push Notifications"
          subtitle="Receive alerts on your device"
          value={notifications}
          onValueChange={setNotifications}
        />
      </View>

      <View style={styles.section}>
        <Text style={styles.sectionTitle}>Display</Text>
        
        <SettingItem
          icon="dark-mode"
          title="Dark Mode"
          subtitle="Use dark theme"
          value={darkMode}
          onValueChange={setDarkMode}
        />
      </View>

      <View style={styles.section}>
        <Text style={styles.sectionTitle}>Data</Text>
        
        <SettingItem
          icon="autorenew"
          title="Auto Refresh"
          subtitle="Automatically update data"
          value={autoRefresh}
          onValueChange={setAutoRefresh}
        />
        
        <SettingItem
          icon="schedule"
          title="Refresh Interval"
          subtitle={`${refreshInterval} seconds`}
          type="button"
        />
      </View>

      <View style={styles.section}>
        <Text style={styles.sectionTitle}>Connection</Text>
        
        <SettingItem
          icon="wifi"
          title="API Endpoint"
          subtitle="http://localhost:5000"
          type="button"
        />
        
        <TouchableOpacity style={styles.testConnectionButton}>
          <Icon name="network-check" size={20} color="#fff" />
          <Text style={styles.testConnectionText}>Test Connection</Text>
        </TouchableOpacity>
      </View>

      <View style={styles.section}>
        <Text style={styles.sectionTitle}>Actions</Text>
        
        <TouchableOpacity style={styles.actionButton} onPress={handleSaveSettings}>
          <Icon name="save" size={20} color="#fff" />
          <Text style={styles.actionButtonText}>Save Settings</Text>
        </TouchableOpacity>
        
        <TouchableOpacity style={styles.actionButton}>
          <Icon name="refresh" size={20} color="#fff" />
          <Text style={styles.actionButtonText}>Refresh Data</Text>
        </TouchableOpacity>
      </View>

      <View style={styles.infoSection}>
        <Text style={styles.infoTitle}>About</Text>
        <Text style={styles.infoText}>
          FinSight AI Mobile Monitor v1.0.0{'\n'}
          Real-time system monitoring{'\n'}
          © 2024 FinSight AI
        </Text>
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
    backgroundColor: '#1976D2',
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
  section: {
    margin: 15,
    marginBottom: 0,
  },
  sectionTitle: {
    fontSize: 18,
    fontWeight: 'bold',
    color: '#333',
    marginBottom: 10,
  },
  settingItem: {
    backgroundColor: '#fff',
    padding: 15,
    marginBottom: 5,
    borderRadius: 8,
    flexDirection: 'row',
    alignItems: 'center',
    elevation: 2,
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 1 },
    shadowOpacity: 0.2,
    shadowRadius: 1.5,
  },
  settingContent: {
    flex: 1,
    flexDirection: 'row',
    alignItems: 'center',
  },
  settingText: {
    marginLeft: 15,
    flex: 1,
  },
  settingTitle: {
    fontSize: 16,
    fontWeight: '600',
    color: '#333',
  },
  settingSubtitle: {
    fontSize: 12,
    color: '#666',
    marginTop: 2,
  },
  settingButton: {
    backgroundColor: '#1976D2',
    paddingHorizontal: 12,
    paddingVertical: 6,
    borderRadius: 4,
  },
  settingButtonText: {
    color: '#fff',
    fontSize: 12,
    fontWeight: 'bold',
  },
  testConnectionButton: {
    backgroundColor: '#4CAF50',
    padding: 15,
    borderRadius: 8,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    marginTop: 10,
  },
  testConnectionText: {
    color: '#fff',
    fontSize: 16,
    fontWeight: 'bold',
    marginLeft: 8,
  },
  actionButton: {
    backgroundColor: '#1976D2',
    padding: 15,
    borderRadius: 8,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    marginTop: 10,
  },
  actionButtonText: {
    color: '#fff',
    fontSize: 16,
    fontWeight: 'bold',
    marginLeft: 8,
  },
  infoSection: {
    margin: 15,
    padding: 15,
    backgroundColor: '#fff',
    borderRadius: 8,
    elevation: 2,
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 1 },
    shadowOpacity: 0.2,
    shadowRadius: 1.5,
  },
  infoTitle: {
    fontSize: 16,
    fontWeight: 'bold',
    color: '#333',
    marginBottom: 8,
  },
  infoText: {
    fontSize: 14,
    color: '#666',
    lineHeight: 20,
  },
});

export default SettingsScreen;'''
        
        with open(screens_dir / "SettingsScreen.js", "w") as f:
            f.write(settings)
        
        # Alert Detail Screen
        alert_detail = '''import React from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity } from 'react-native';
import Icon from 'react-native-vector-icons/MaterialIcons';

const AlertDetailScreen = ({ route, navigation }) => {
  const { alert } = route.params;

  const getSeverityColor = (severity) => {
    switch (severity) {
      case 'critical': return '#F44336';
      case 'warning': return '#FF9800';
      default: return '#4CAF50';
    }
  };

  const getSeverityIcon = (severity) => {
    switch (severity) {
      case 'critical': return 'error';
      case 'warning': return 'warning';
      default: return 'info';
    }
  };

  return (
    <ScrollView style={styles.container}>
      <View style={styles.header}>
        <View style={styles.headerTop}>
          <Icon 
            name={getSeverityIcon(alert.severity)} 
            size={32} 
            color={getSeverityColor(alert.severity)} 
          />
          <View style={[styles.severityBadge, { backgroundColor: getSeverityColor(alert.severity) }]}>
            <Text style={styles.severityText}>{alert.severity.toUpperCase()}</Text>
          </View>
        </View>
        <Text style={styles.alertTitle}>{alert.title}</Text>
        <Text style={styles.alertCategory}>{alert.category}</Text>
      </View>

      <View style={styles.content}>
        <View style={styles.section}>
          <Text style={styles.sectionTitle}>Description</Text>
          <Text style={styles.description}>{alert.description}</Text>
        </View>

        <View style={styles.section}>
          <Text style={styles.sectionTitle}>Details</Text>
          
          <View style={styles.detailRow}>
            <Icon name="schedule" size={16} color="#666" />
            <Text style={styles.detailLabel}>Time:</Text>
            <Text style={styles.detailValue}>
              {new Date(alert.timestamp).toLocaleString()}
            </Text>
          </View>
          
          <View style={styles.detailRow}>
            <Icon name="fingerprint" size={16} color="#666" />
            <Text style={styles.detailLabel}>ID:</Text>
            <Text style={styles.detailValue}>{alert.id}</Text>
          </View>
          
          {alert.acknowledged && (
            <View style={styles.detailRow}>
              <Icon name="check-circle" size={16} color="#4CAF50" />
              <Text style={styles.detailLabel}>Acknowledged:</Text>
              <Text style={styles.detailValue}>
                {alert.acknowledged_by} at {new Date(alert.acknowledged_at).toLocaleString()}
              </Text>
            </View>
          )}
        </View>

        {alert.metadata && Object.keys(alert.metadata).length > 0 && (
          <View style={styles.section}>
            <Text style={styles.sectionTitle}>Metadata</Text>
            {Object.entries(alert.metadata).map(([key, value]) => (
              <View key={key} style={styles.metadataRow}>
                <Text style={styles.metadataKey}>{key}:</Text>
                <Text style={styles.metadataValue}>{JSON.stringify(value)}</Text>
              </View>
            ))}
          </View>
        )}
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
    backgroundColor: '#fff',
    padding: 20,
    borderBottomWidth: 1,
    borderBottomColor: '#eee',
  },
  headerTop: {
    flexDirection: 'row',
    alignItems: 'center',
    marginBottom: 15,
  },
  severityBadge: {
    marginLeft: 15,
    paddingHorizontal: 12,
    paddingVertical: 4,
    borderRadius: 16,
  },
  severityText: {
    fontSize: 12,
    fontWeight: 'bold',
    color: '#fff',
  },
  alertTitle: {
    fontSize: 24,
    fontWeight: 'bold',
    color: '#333',
    marginBottom: 8,
  },
  alertCategory: {
    fontSize: 14,
    color: '#666',
    textTransform: 'uppercase',
  },
  content: {
    padding: 20,
  },
  section: {
    marginBottom: 20,
  },
  sectionTitle: {
    fontSize: 18,
    fontWeight: 'bold',
    color: '#333',
    marginBottom: 10,
  },
  description: {
    fontSize: 16,
    color: '#666',
    lineHeight: 24,
  },
  detailRow: {
    flexDirection: 'row',
    alignItems: 'center',
    marginBottom: 8,
  },
  detailLabel: {
    fontSize: 14,
    fontWeight: '600',
    color: '#333',
    marginLeft: 8,
    marginRight: 8,
    minWidth: 80,
  },
  detailValue: {
    fontSize: 14,
    color: '#666',
    flex: 1,
  },
  metadataRow: {
    marginBottom: 8,
  },
  metadataKey: {
    fontSize: 14,
    fontWeight: '600',
    color: '#333',
    marginBottom: 2,
  },
  metadataValue: {
    fontSize: 14,
    color: '#666',
    fontFamily: 'monospace',
  },
});

export default AlertDetailScreen;'''
        
        with open(screens_dir / "AlertDetailScreen.js", "w") as f:
            f.write(alert_detail)
    
    def generate_components(self):
        """Generate reusable components"""
        components_dir = self.output_dir / "src" / "components"
        components_dir.mkdir(parents=True, exist_ok=True)
        
        # Connection Status Component
        connection_status = '''import React from 'react';
import { View, Text, StyleSheet } from 'react-native';
import Icon from 'react-native-vector-icons/MaterialIcons';

const ConnectionStatus = ({ status }) => {
  const getStatusConfig = () => {
    switch (status) {
      case 'connected':
        return { icon: 'wifi', color: '#4CAF50', text: 'Connected' };
      case 'disconnected':
        return { icon: 'wifi-off', color: '#FF9800', text: 'Disconnected' };
      case 'error':
        return { icon: 'error', color: '#F44336', text: 'Error' };
      default:
        return { icon: 'wifi-off', color: '#FF9800', text: 'Unknown' };
    }
  };

  const config = getStatusConfig();

  return (
    <View style={styles.container}>
      <Icon name={config.icon} size={16} color={config.color} />
      <Text style={[styles.text, { color: config.color }]}>{config.text}</Text>
    </View>
  );
};

const styles = StyleSheet.create({
  container: {
    flexDirection: 'row',
    alignItems: 'center',
  },
  text: {
    fontSize: 12,
    marginLeft: 4,
  },
});

export default ConnectionStatus;'''
        
        with open(components_dir / "ConnectionStatus.js", "w") as f:
            f.write(connection_status)
        
        # Metric Card Component
        metric_card = '''import React from 'react';
import { View, Text, StyleSheet, TouchableOpacity } from 'react-native';
import Icon from 'react-native-vector-icons/MaterialIcons';

const MetricCard = ({ 
  title, 
  value, 
  icon, 
  color = '#1976D2', 
  subtitle, 
  onPress,
  trend,
  trendValue 
}) => {
  const renderTrend = () => {
    if (!trend || !trendValue) return null;
    
    const trendIcon = trend === 'up' ? 'trending-up' : 'trending-down';
    const trendColor = trend === 'up' ? '#4CAF50' : '#F44336';
    
    return (
      <View style={styles.trendContainer}>
        <Icon name={trendIcon} size={14} color={trendColor} />
        <Text style={[styles.trendValue, { color: trendColor }]}>
          {trendValue}
        </Text>
      </View>
    );
  };

  const CardWrapper = onPress ? TouchableOpacity : View;

  return (
    <CardWrapper style={[styles.card, { borderLeftColor: color }]} onPress={onPress}>
      <View style={styles.header}>
        <View style={styles.titleContainer}>
          {icon && <Icon name={icon} size={20} color={color} />}
          <Text style={styles.title}>{title}</Text>
        </View>
        {renderTrend()}
      </View>
      
      <Text style={[styles.value, { color }]}>{value}</Text>
      
      {subtitle && (
        <Text style={styles.subtitle}>{subtitle}</Text>
      )}
    </CardWrapper>
  );
};

const styles = StyleSheet.create({
  card: {
    backgroundColor: '#fff',
    padding: 16,
    borderRadius: 8,
    borderLeftWidth: 4,
    marginVertical: 4,
    elevation: 2,
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 1 },
    shadowOpacity: 0.2,
    shadowRadius: 1.5,
  },
  header: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 8,
  },
  titleContainer: {
    flexDirection: 'row',
    alignItems: 'center',
    flex: 1,
  },
  title: {
    fontSize: 14,
    color: '#666',
    marginLeft: 8,
    fontWeight: '500',
  },
  trendContainer: {
    flexDirection: 'row',
    alignItems: 'center',
  },
  trendValue: {
    fontSize: 12,
    marginLeft: 2,
    fontWeight: 'bold',
  },
  value: {
    fontSize: 24,
    fontWeight: 'bold',
    marginBottom: 4,
  },
  subtitle: {
    fontSize: 12,
    color: '#999',
  },
});

export default MetricCard;'''
        
        with open(components_dir / "MetricCard.js", "w") as f:
            f.write(metric_card)
    
    def generate_services(self):
        """Generate service modules"""
        services_dir = self.output_dir / "src" / "services"
        services_dir.mkdir(parents=True, exist_ok=True)
        
        # API Service
        api_service = '''import AsyncStorage from '@react-native-async-storage/async-storage';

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

export default new ApiService();'''
        
        with open(services_dir / "ApiService.js", "w") as f:
            f.write(api_service)
        
        # Notification Service
        notification_service = '''import PushNotification from 'react-native-push-notification';
import AsyncStorage from '@react-native-async-storage/async-storage';

class NotificationService {
  constructor() {
    this.configure();
  }

  configure() {
    PushNotification.configure({
      onRegister: function(token) {
        console.log('Push notification token:', token);
      },
      onNotification: function(notification) {
        console.log('Notification received:', notification);
      },
      permissions: {
        alert: true,
        badge: true,
        sound: true,
      },
      popInitialNotification: true,
      requestPermissions: Platform.OS === 'ios',
    });

    // Create notification channel for Android
    if (Platform.OS === 'android') {
      PushNotification.createChannel({
        channelId: 'monitoring-alerts',
        channelName: 'Monitoring Alerts',
        channelDescription: 'Notifications for system alerts',
        playSound: true,
        soundName: 'default',
        importance: 4,
        vibrate: true,
      });
    }
  }

  async showAlertNotification(alert) {
    const sound = alert.severity === 'critical' ? 'default' : 'default';
    
    PushNotification.localNotification({
      id: alert.id,
      title: alert.title,
      message: alert.description,
      playSound: true,
      soundName: sound,
      importance: alert.severity === 'critical' ? 'max' : 'high',
      userInfo: {
        alertId: alert.id,
        severity: alert.severity,
        category: alert.category,
      },
    });

    // Store notification for history
    await this.storeNotification(alert);
  }

  async showSystemNotification(title, message, type = 'info') {
    PushNotification.localNotification({
      title: title,
      message: message,
      playSound: true,
      soundName: 'default',
      userInfo: { type },
    });
  }

  async storeNotification(notification) {
    try {
      const notifications = await AsyncStorage.getItem('notification_history');
      const parsedNotifications = notifications ? JSON.parse(notifications) : [];
      
      parsedNotifications.unshift({
        ...notification,
        stored_at: new Date().toISOString(),
      });
      
      // Keep only last 100 notifications
      const trimmedNotifications = parsedNotifications.slice(0, 100);
      
      await AsyncStorage.setItem('notification_history', JSON.stringify(trimmedNotifications));
    } catch (error) {
      console.error('Error storing notification:', error);
    }
  }

  async getNotificationHistory() {
    try {
      const notifications = await AsyncStorage.getItem('notification_history');
      return notifications ? JSON.parse(notifications) : [];
    } catch (error) {
      console.error('Error getting notification history:', error);
      return [];
    }
  }

  async clearNotificationHistory() {
    try {
      await AsyncStorage.removeItem('notification_history');
    } catch (error) {
      console.error('Error clearing notification history:', error);
    }
  }

  async requestPermissions() {
    return new Promise((resolve, reject) => {
      PushNotification.requestPermissions()
        .then(permissions => resolve(permissions))
        .catch(error => reject(error));
    });
  }

  // Schedule recurring notifications
  scheduleRecurringNotification(id, title, message, interval, data = {}) {
    PushNotification.localNotificationSchedule({
      id: id,
      title: title,
      message: message,
      date: new Date(Date.now() + interval * 1000),
      userInfo: data,
      repeatType: 'time',
      actions: ['View', 'Dismiss'],
    });
  }

  cancelAllNotifications() {
    PushNotification.cancelAllLocalNotifications();
  }

  cancelNotification(id) {
    PushNotification.cancelLocalNotification(id);
  }
}

export default new NotificationService();'''
        
        with open(services_dir / "NotificationService.js", "w") as f:
            f.write(notification_service)
    
    def generate_styles(self):
        """Generate style definitions"""
        styles_dir = self.output_dir / "src" / "styles"
        styles_dir.mkdir(parents=True, exist_ok=True)
        
        common_styles = '''import { StyleSheet } from 'react-native';

export const colors = {
  primary: '#1976D2',
  primaryDark: '#1565C0',
  secondary: '#42A5F5',
  success: '#4CAF50',
  warning: '#FF9800',
  error: '#F44336',
  info: '#2196F3',
  light: '#F5F5F5',
  dark: '#424242',
  text: '#212121',
  textSecondary: '#757575',
  border: '#E0E0E0',
  white: '#FFFFFF',
  black: '#000000',
};

export const typography = {
  h1: {
    fontSize: 32,
    fontWeight: 'bold',
    color: colors.text,
  },
  h2: {
    fontSize: 24,
    fontWeight: 'bold',
    color: colors.text,
  },
  h3: {
    fontSize: 20,
    fontWeight: 'bold',
    color: colors.text,
  },
  body: {
    fontSize: 16,
    color: colors.text,
  },
  caption: {
    fontSize: 12,
    color: colors.textSecondary,
  },
};

export const spacing = {
  xs: 4,
  sm: 8,
  md: 16,
  lg: 24,
  xl: 32,
  xxl: 48,
};

export const borderRadius = {
  sm: 4,
  md: 8,
  lg: 12,
  xl: 16,
};

export const shadows = {
  small: {
    shadowColor: colors.black,
    shadowOffset: { width: 0, height: 1 },
    shadowOpacity: 0.2,
    shadowRadius: 1.5,
    elevation: 2,
  },
  medium: {
    shadowColor: colors.black,
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.25,
    shadowRadius: 3.84,
    elevation: 5,
  },
  large: {
    shadowColor: colors.black,
    shadowOffset: { width: 0, height: 4 },
    shadowOpacity: 0.30,
    shadowRadius: 4.65,
    elevation: 8,
  },
};

export const commonStyles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: colors.light,
  },
  card: {
    backgroundColor: colors.white,
    borderRadius: borderRadius.md,
    padding: spacing.md,
    marginVertical: spacing.xs,
    ...shadows.small,
  },
  button: {
    backgroundColor: colors.primary,
    padding: spacing.md,
    borderRadius: borderRadius.md,
    alignItems: 'center',
  },
  buttonText: {
    color: colors.white,
    fontSize: 16,
    fontWeight: 'bold',
  },
  textInput: {
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: borderRadius.md,
    padding: spacing.md,
    fontSize: 16,
  },
  gradient: {
    flex: 1,
  },
});'''
        
        with open(styles_dir / "CommonStyles.js", "w") as f:
            f.write(common_styles)
    
    def generate_config(self):
        """Generate configuration files"""
        config = {
            "monitoring": {
                "api_base_url": "http://localhost:5000/api",
                "websocket_url": "ws://localhost:5000",
                "refresh_interval": 30,
                "alert_sound": True,
                "push_notifications": True,
                "auto_acknowledge": False,
                "data_retention_days": 30
            },
            "display": {
                "theme": "light",
                "chart_animation": True,
                "show_trends": True,
                "metric_cards_per_row": 2,
                "chart_points": 50
            },
            "alerts": {
                "critical_alerts_only": False,
                "sound_enabled": True,
                "vibration_enabled": True,
                "group_similar_alerts": True,
                "auto_refresh_on_alert": True
            },
            "performance": {
                "max_concurrent_requests": 5,
                "request_timeout": 10000,
                "cache_enabled": True,
                "cache_duration": 300,
                "offline_mode": False
            }
        }
        
        with open(self.output_dir / "app-config.json", "w") as f:
            json.dump(config, f, indent=2)

def create_mobile_app():
    """Create the complete mobile app"""
    print("Creating mobile app interface...")
    
    mobile_app = MobileAppInterface()
    mobile_app.generate_app_files()
    
    print(f"Mobile app files generated in: {mobile_app.output_dir}")
    print("\nTo run the mobile app:")
    print("1. cd ./monitoring_system/mobile_app")
    print("2. npm install")
    print("3. npm run android  # or npm run ios")
    
    return mobile_app.output_dir

if __name__ == "__main__":
    create_mobile_app()