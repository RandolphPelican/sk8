import { useEffect } from 'react';
import { ActivityIndicator, View } from 'react-native';
import { router, Stack } from 'expo-router';
import { StatusBar } from 'expo-status-bar';
import { color } from '../components/ui';
import { useAuth } from '../lib/auth';
import { setUpPush } from '../lib/push';

export default function Layout() {
  const { ready, user, start } = useAuth();
  const signedIn = !!user;

  useEffect(() => {
    start();
  }, [start]);

  useEffect(() => {
    if (!signedIn) return;
    let remove = () => {};
    let gone = false;
    setUpPush((id) => router.push(`/match/${id}`)).then((r) => (gone ? r() : (remove = r)));
    return () => {
      gone = true;
      remove();
    };
  }, [signedIn]);

  if (!ready) {
    return (
      <View style={{ flex: 1, justifyContent: 'center', backgroundColor: color.bg }}>
        <ActivityIndicator color={color.accent} />
      </View>
    );
  }

  return (
    <>
      <StatusBar style="light" />
      <Stack screenOptions={{ headerShown: false, contentStyle: { backgroundColor: color.bg } }}>
        <Stack.Protected guard={signedIn}>
          <Stack.Screen name="(tabs)" />
          <Stack.Screen name="match/[id]" />
          <Stack.Screen name="camera/[id]" options={{ gestureEnabled: false }} />
          <Stack.Screen name="player/[username]" />
        </Stack.Protected>
        <Stack.Protected guard={!signedIn}>
          <Stack.Screen name="login" />
        </Stack.Protected>
      </Stack>
    </>
  );
}
