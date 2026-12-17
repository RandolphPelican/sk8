// Push needs a real build with an EAS project; anywhere else this quietly does nothing.
import { Platform } from 'react-native';
import Constants, { ExecutionEnvironment } from 'expo-constants';
import { api } from './api';
import { language } from './i18n';

const supported = Platform.OS === 'android' && Constants.executionEnvironment !== ExecutionEnvironment.StoreClient;

export async function setUpPush(openMatch: (id: string) => void): Promise<() => void> {
  if (!supported) return () => {};
  const Notifications = require('expo-notifications') as typeof import('expo-notifications');
  Notifications.setNotificationHandler({
    handleNotification: async () => ({
      shouldShowBanner: true, shouldShowList: true, shouldPlaySound: true, shouldSetBadge: false,
    }),
  });
  const sub = Notifications.addNotificationResponseReceivedListener((response) => {
    const id = response.notification.request.content.data?.match_id;
    if (typeof id === 'string') openMatch(id);
  });
  try {
    await Notifications.setNotificationChannelAsync('default', {
      name: 'SK8', importance: Notifications.AndroidImportance.HIGH,
    });
    const { granted } = await Notifications.requestPermissionsAsync();
    const projectId = Constants.expoConfig?.extra?.eas?.projectId;
    if (granted && projectId) {
      const token = await Notifications.getExpoPushTokenAsync({ projectId });
      await api.post('/users/push-token', { expo_push_token: token.data, language });
    }
  } catch (error) {
    console.warn('push setup failed', error);
  }
  return () => sub.remove();
}
