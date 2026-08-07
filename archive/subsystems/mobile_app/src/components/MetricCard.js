import React from 'react';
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

export default MetricCard;