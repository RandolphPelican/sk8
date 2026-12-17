import { type ReactNode, useState } from 'react';
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, Text, TextInput, type TextInputProps, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

export const color = {
  bg: '#111111', card: '#1d1d20', line: '#33333a', text: '#f5f5f5', dim: '#9a9aa2',
  accent: '#d7ff2f', danger: '#ff5a52',
};

export function Screen({ children, scroll = true }: { children: ReactNode; scroll?: boolean }) {
  return (
    <SafeAreaView style={styles.screen} edges={['top', 'left', 'right', 'bottom']}>
      {scroll ? (
        <ScrollView contentContainerStyle={styles.content} keyboardShouldPersistTaps="handled">{children}</ScrollView>
      ) : (
        <View style={[styles.content, { flex: 1 }]}>{children}</View>
      )}
    </SafeAreaView>
  );
}

export function Button({ title, onPress, kind = 'primary', disabled, small }: {
  title: string; onPress: () => unknown; kind?: 'primary' | 'plain' | 'danger'; disabled?: boolean; small?: boolean;
}) {
  const [busy, setBusy] = useState(false);
  const off = disabled || busy;
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityState={{ disabled: !!off }}
      disabled={off}
      onPress={async () => {
        setBusy(true); // a double tap must not send twice
        try {
          await onPress();
        } finally {
          setBusy(false);
        }
      }}
      style={({ pressed }) => [styles.button, styles[kind], small && styles.small, (off || pressed) && { opacity: 0.55 }]}
    >
      {busy ? <ActivityIndicator color={kind === 'primary' ? color.bg : color.text} /> : (
        <Text style={[styles.buttonText, kind === 'primary' && { color: color.bg }, small && { fontSize: 14 }]}>{title}</Text>
      )}
    </Pressable>
  );
}

export const Back = ({ title, onPress }: { title: string; onPress: () => unknown }) => (
  <View style={{ alignSelf: 'flex-start' }}>
    <Button small kind="plain" title={title} onPress={onPress} />
  </View>
);

export function Field(props: TextInputProps) {
  return <TextInput placeholderTextColor={color.dim} autoCapitalize="none" {...props} style={[styles.field, props.style]} />;
}

export function Choice<T extends string | number>({ options, value, onChange }: {
  options: [T, string][]; value: T; onChange: (v: T) => void;
}) {
  return (
    <View style={styles.row}>
      {options.map(([option, label]) => (
        <Pressable
          key={String(option)}
          accessibilityRole="button"
          accessibilityState={{ selected: option === value }}
          onPress={() => onChange(option)}
          style={[styles.choice, option === value && { borderColor: color.accent }]}
        >
          <Text style={[styles.text, option === value && { color: color.accent }]}>{label}</Text>
        </Pressable>
      ))}
    </View>
  );
}

export const Card = ({ children }: { children: ReactNode }) => <View style={styles.card}>{children}</View>;
export const Title = ({ children }: { children: ReactNode }) => <Text style={styles.title}>{children}</Text>;
export const Heading = ({ children }: { children: ReactNode }) => <Text style={styles.heading}>{children}</Text>;
export const Body = ({ children, dim, danger }: { children: ReactNode; dim?: boolean; danger?: boolean }) => (
  <Text style={[styles.text, dim && { color: color.dim }, danger && { color: color.danger }]}>{children}</Text>
);

export const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: color.bg },
  content: { padding: 16, gap: 12 },
  title: { color: color.accent, fontSize: 44, fontWeight: '900', fontStyle: 'italic' },
  heading: { color: color.text, fontSize: 18, fontWeight: '800', marginTop: 8 },
  text: { color: color.text, fontSize: 16 },
  button: { borderRadius: 10, paddingVertical: 14, paddingHorizontal: 18, alignItems: 'center', borderWidth: 1 },
  small: { paddingVertical: 8, paddingHorizontal: 12 },
  primary: { backgroundColor: color.accent, borderColor: color.accent },
  plain: { borderColor: color.line },
  danger: { borderColor: color.danger },
  buttonText: { color: color.text, fontSize: 16, fontWeight: '700' },
  field: { color: color.text, backgroundColor: color.card, borderRadius: 10, padding: 14, fontSize: 16 },
  card: { backgroundColor: color.card, borderRadius: 12, padding: 14, gap: 8 },
  row: { flexDirection: 'row', gap: 8, flexWrap: 'wrap', alignItems: 'center' },
  choice: { borderWidth: 1, borderColor: color.line, borderRadius: 10, paddingVertical: 10, paddingHorizontal: 16 },
});
