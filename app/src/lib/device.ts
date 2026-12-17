// Everything that needs the phone itself lives here, so a test harness can
// replace this one file and run the rest of the app in a browser.
import { Alert } from 'react-native';
import * as SecureStore from 'expo-secure-store';
import { File, Paths } from 'expo-file-system';

export const secure = {
  get: (key: string) => SecureStore.getItemAsync(key),
  set: (key: string, value: string) => SecureStore.setItemAsync(key, value),
  remove: (key: string) => SecureStore.deleteItemAsync(key),
};

/** Move a fresh recording somewhere the OS won't clear, so a take survives a restart. */
export async function keepTake(uri: string): Promise<string> {
  const source = new File(uri);
  const target = new File(Paths.document, `take-${Date.now()}.mp4`);
  await source.move(target);
  return target.uri;
}

export function takeSize(uri: string): number {
  const file = new File(uri);
  return file.exists ? file.size : 0;
}

export function discardTake(uri: string): void {
  const file = new File(uri);
  if (file.exists) file.delete();
}

export async function uploadTake(uri: string, url: string): Promise<void> {
  const result = await new File(uri).upload(url, { httpMethod: 'PUT', headers: { 'Content-Type': 'video/mp4' } });
  if (result.status >= 300) throw new Error(`upload failed (${result.status})`);
}

export function confirm(message: string, ok: string, cancel: string): Promise<boolean> {
  return new Promise((resolve) => {
    Alert.alert('SK8', message, [
      { text: cancel, style: 'cancel', onPress: () => resolve(false) },
      { text: ok, style: 'destructive', onPress: () => resolve(true) },
    ], { cancelable: true, onDismiss: () => resolve(false) });
  });
}
