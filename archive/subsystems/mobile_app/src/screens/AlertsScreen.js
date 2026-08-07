import React, { useState, useEffect } from 'react';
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

export default AlertsScreen;