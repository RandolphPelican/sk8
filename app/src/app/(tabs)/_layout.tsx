import { Text } from 'react-native';
import { Tabs } from 'expo-router';
import { color } from '../../components/ui';
import { t } from '../../lib/i18n';

const icon = (glyph: string) =>
  function TabIcon({ color: tint }: { color: unknown }) {
    return <Text style={{ color: tint as string, fontSize: 18 }}>{glyph}</Text>;
  };

export default function TabsLayout() {
  return (
    <Tabs screenOptions={{
      headerShown: false,
      tabBarStyle: { backgroundColor: color.card, borderTopColor: color.line },
      tabBarActiveTintColor: color.accent,
      tabBarInactiveTintColor: color.dim,
    }}>
      <Tabs.Screen name="index" options={{ title: t('play'), tabBarIcon: icon('▶') }} />
      <Tabs.Screen name="profile" options={{ title: t('profile'), tabBarIcon: icon('★') }} />
    </Tabs>
  );
}
