import React, { useState, useEffect } from 'react';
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

export default App;