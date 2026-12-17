import { useState } from 'react';
import { Linking, Pressable, Text, View } from 'react-native';
import { Body, Button, Choice, color, Field, Screen, styles, Title } from '../components/ui';
import { API_URL, messageFor } from '../lib/api';
import { useAuth } from '../lib/auth';
import { t } from '../lib/i18n';

export default function Login() {
  const { signIn, config } = useAuth();
  const [creating, setCreating] = useState(false);
  const [username, setUsername] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [stance, setStance] = useState<'regular' | 'goofy'>('regular');
  const [agreed, setAgreed] = useState(false);
  const [error, setError] = useState('');

  const submit = async () => {
    setError('');
    try {
      const name = username.trim();
      if (creating) {
        await signIn('register', { username: name, email: email.trim(), password, stance, accept_terms: agreed });
      } else {
        await signIn('login', { username: name, password });
      }
    } catch (e) {
      setError(messageFor(e));
    }
  };

  const incomplete = !username || !password || (creating && (!email || !agreed));

  return (
    <Screen>
      <Title>SK8</Title>
      <Body dim>{t('tagline')}</Body>
      <Field placeholder={t('username')} value={username} onChangeText={setUsername} autoCorrect={false} maxLength={20} autoComplete={creating ? 'username-new' : 'username'} />
      {creating && <Field placeholder={t('email')} value={email} onChangeText={setEmail} keyboardType="email-address" autoComplete="email" />}
      <Field placeholder={t('password')} value={password} onChangeText={setPassword} secureTextEntry autoComplete={creating ? 'new-password' : 'current-password'} />
      {creating && (
        <>
          <Choice options={[['regular', t('regular')], ['goofy', t('goofy')]]} value={stance} onChange={setStance} />
          <Pressable
            accessibilityRole="checkbox"
            accessibilityState={{ checked: agreed }}
            onPress={() => setAgreed(!agreed)}
            style={[styles.row, { flexWrap: 'nowrap' }]}
          >
            <Text style={{ color: color.accent, fontSize: 24 }}>{agreed ? '☑' : '☐'}</Text>
            <Text style={[styles.text, { flex: 1 }]}>{t('agree', { age: config.min_age })}</Text>
          </Pressable>
          <View style={styles.row}>
            <Button small kind="plain" title={t('terms')} onPress={() => Linking.openURL(`${API_URL}/terms`)} />
            <Button small kind="plain" title={t('privacy')} onPress={() => Linking.openURL(`${API_URL}/privacy`)} />
          </View>
        </>
      )}
      {!!error && <Body danger>{error}</Body>}
      <Button title={t(creating ? 'register' : 'login')} onPress={submit} disabled={incomplete} />
      <Button kind="plain" title={t(creating ? 'haveAccount' : 'needAccount')} onPress={() => { setCreating(!creating); setError(''); }} />
    </Screen>
  );
}
