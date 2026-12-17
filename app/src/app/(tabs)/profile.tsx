import { useState } from 'react';
import { Linking, View } from 'react-native';
import { router } from 'expo-router';
import { Body, Button, Card, Field, Heading, Screen, styles, Title } from '../../components/ui';
import { Video } from '../../components/Video';
import { api, API_URL, messageFor } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { confirm } from '../../lib/device';
import { sides, turnOf, type Clip, type Match } from '../../lib/game';
import { t } from '../../lib/i18n';
import { usePoll } from '../../lib/usePoll';

type Blocked = { blocked_id: string; blocked_username: string };

export default function Profile() {
  const { user, refresh, signOut } = useAuth();
  const me = user!;
  const [highlights, setHighlights] = useState<Clip[]>([]);
  const [history, setHistory] = useState<Match[]>([]);
  const [blocked, setBlocked] = useState<Blocked[]>([]);
  const [deleting, setDeleting] = useState(false);
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');

  const load = async () => {
    const [, pins, past, blocks] = await Promise.all([
      refresh(),
      api.get<{ clips: Clip[] }>(`/users/${encodeURIComponent(me.username)}/highlights`),
      api.get<{ matches: Match[] }>('/matches/history'),
      api.get<{ blocks: Blocked[] }>('/moderation/blocks'),
    ]);
    setHighlights(pins.data.clips);
    setHistory(past.data.matches);
    setBlocked(blocks.data.blocks);
  };
  usePoll(load, 15000);

  const act = async (work: () => Promise<unknown>) => {
    try {
      setError('');
      await work();
    } catch (e) {
      setError(messageFor(e));
    }
  };

  const unpin = (id: string) => act(async () => {
    await api.delete(`/clips/${id}/highlight`);
    await load();
  });
  const unblock = (id: string) => act(async () => {
    await api.delete(`/moderation/block/${id}`);
    await load();
  });
  const deleteAccount = () => act(async () => {
    if (!(await confirm(t('deleteAsk'), t('deleteConfirm'), t('cancel')))) return;
    await api.post('/auth/delete-account', { password });
    await signOut();
  });

  return (
    <Screen>
      <Title>{me.username}</Title>
      <Body dim>{t(me.stance)} · {t('stats', { wins: me.wins, losses: me.losses, streak: me.current_streak })}</Body>
      {!!error && <Body danger>{error}</Body>}

      <Heading>{t('highlights')}</Heading>
      {highlights.length === 0 && <Body dim>{t('noHighlights')}</Body>}
      {highlights.map((clip) => (
        <Card key={clip.id}>
          {!!clip.trick_name && <Body>{clip.trick_name}</Body>}
          <Video url={clip.video_url} />
          <Button small kind="plain" title={t('unpin')} onPress={() => unpin(clip.id)} />
        </Card>
      ))}

      <Heading>{t('history')}</Heading>
      {history.length === 0 && <Body dim>{t('noGames')}</Body>}
      {history.map((match) => (
        <Button
          key={match.id}
          small
          kind="plain"
          title={`${t('vs', { name: sides(match, me.id).them.name ?? '?' })} · ${t(turnOf(match, me.id) === 'won' ? 'win' : 'loss')}`}
          onPress={() => router.push(`/match/${match.id}`)}
        />
      ))}

      {blocked.length > 0 && <Heading>{t('blocked')}</Heading>}
      {blocked.map((b) => (
        <View key={b.blocked_id} style={[styles.row, { justifyContent: 'space-between' }]}>
          <Body>{b.blocked_username}</Body>
          <Button small kind="plain" title={t('unblock')} onPress={() => unblock(b.blocked_id)} />
        </View>
      ))}

      <View style={styles.row}>
        <Button small kind="plain" title={t('terms')} onPress={() => Linking.openURL(`${API_URL}/terms`)} />
        <Button small kind="plain" title={t('privacy')} onPress={() => Linking.openURL(`${API_URL}/privacy`)} />
      </View>
      <Button kind="plain" title={t('logout')} onPress={() => signOut(true)} />
      <Button small kind="danger" title={t('deleteAccount')} onPress={() => setDeleting(!deleting)} />
      {deleting && (
        <Card>
          <Body>{t('deleteAsk')}</Body>
          <Field placeholder={t('password')} value={password} onChangeText={setPassword} secureTextEntry autoComplete="current-password" />
          <Button kind="danger" title={t('deleteConfirm')} disabled={!password} onPress={deleteAccount} />
        </Card>
      )}
    </Screen>
  );
}
