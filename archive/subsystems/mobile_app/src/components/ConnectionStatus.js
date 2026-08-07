import React from 'react';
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

export default ConnectionStatus;