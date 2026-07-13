import React from 'react';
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

export default AlertDetailScreen;