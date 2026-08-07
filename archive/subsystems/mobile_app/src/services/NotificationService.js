import PushNotification from 'react-native-push-notification';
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

export default new NotificationService();