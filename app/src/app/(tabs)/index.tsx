import { useCallback, useEffect, useRef, useState } from 'react';
import { AppState, Pressable, View } from 'react-native';
import { router, useFocusEffect } from 'expo-router';
import { Body, Button, Card, Choice, Heading, Screen, styles, Title } from '../../components/ui';
import { api, messageFor } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { clock, sides, turnOf, type Match } from '../../lib/game';
import { t } from '../../lib/i18n';
import { usePoll } from '../../lib/usePoll';

type OpenGame = { id: string; player1_username: string; player1_stance: 'regular' | 'goofy'; target_letters: number };
type Queue = { in_queue: boolean; match_id: string | null; queued_for_seconds: number | null };

const OFFER_OPEN_GAME_AFTER = 60;
const lengthName = (letters: number) => (letters === 3 ? 'SK8' : 'SKATE');

export default function Play() {
  const me = useAuth((s) => s.user)!;
  const [length, setLength] = useState<3 | 5>(3);
  const [waited, setWaited] = useState<number | null>(null); // null = not queuing
  const [mine, setMine] = useState<Match[]>([]);
  const [open, setOpen] = useState<OpenGame[]>([]);
  const [error, setError] = useState('');
  const queuing = useRef(false);

  const load = async () => {
    try {
      const [active, others] = await Promise.all([
        api.get<{ matches: Match[] }>('/matches/active'),
        api.get<{ games: OpenGame[] }>('/matches/open/list'),
      ]);
      setMine(active.data.matches);
      setOpen(others.data.games);
      setError('');
    } catch (e) {
      setError(messageFor(e));
    }
  };

  const applyQueue = (q: Queue) => {
    if (q.match_id) {
      queuing.current = false;
      setWaited(null);
      router.push(`/match/${q.match_id}`);
    } else if (q.in_queue) {
      setWaited(q.queued_for_seconds ?? 0);
    } else {
      queuing.current = false;
      setWaited(null);
    }
  };

  usePoll(async () => {
    if (queuing.current) {
      const { data } = await api.get<Queue>('/matches/queue/status');
      if (queuing.current) applyQueue(data); // ignore the answer if they cancelled meanwhile
    }
    await load();
  });

  const stopQueue = useCallback(async () => {
    if (!queuing.current) return;
    queuing.current = false;
    setWaited(null);
    await api.post('/matches/queue/leave').catch(() => {});
  }, []);

  // Only players actually looking at this screen are matchable.
  useFocusEffect(useCallback(() => () => { stopQueue(); }, [stopQueue]));
  useEffect(() => {
    const sub = AppState.addEventListener('change', (state) => { if (state !== 'active') stopQueue(); });
    return () => sub.remove();
  }, [stopQueue]);

  const act = async (work: () => Promise<void>) => {
    try {
      setError('');
      await work();
    } catch (e) {
      setError(messageFor(e));
    }
  };

  const find = () => act(async () => {
    queuing.current = true;
    setWaited(0);
    try {
      const { data } = await api.post<Queue>('/matches/queue/join', { target_letters: length });
      if (queuing.current) applyQueue(data);
    } catch (e) {
      queuing.current = false;
      setWaited(null);
      throw e;
    }
  });

  const leaveOpenGame = () => act(async () => {
    await stopQueue();
    await api.post('/matches/open/create', { target_letters: length });
    await load();
  });

  const take = (id: string) => act(async () => {
    await api.post(`/matches/open/${id}/join`);
    router.push(`/match/${id}`);
  });

  const cancel = (id: string) => act(async () => {
    await api.delete(`/matches/open/${id}`);
    await load();
  });

  return (
    <Screen>
      <Title>SK8</Title>
      <Choice options={[[3, 'SK8'], [5, 'SKATE']]} value={length} onChange={(v) => { stopQueue(); setLength(v); }} />
      {waited === null ? (
        <Button title={t('findGame')} onPress={find} />
      ) : (
        <Card>
          <Body>{t('searching', { time: clock(waited) })}</Body>
          {waited >= OFFER_OPEN_GAME_AFTER && <Button title={t('leaveOpen')} onPress={leaveOpenGame} />}
          <Button kind="plain" title={t('cancel')} onPress={stopQueue} />
        </Card>
      )}
      {!!error && <Body danger>{error}</Body>}

      <Heading>{t('yourGames')}</Heading>
      {mine.length === 0 && <Body dim>{t('noGames')}</Body>}
      {mine.map((match) => {
        if (match.status === 'pending') {
          return (
            <Card key={match.id}>
              <Body>{lengthName(match.target_letters)} · {t('waitingOpponent')}</Body>
              <Button small kind="plain" title={t('cancel')} onPress={() => cancel(match.id)} />
            </Card>
          );
        }
        const { them } = sides(match, me.id);
        const myTurn = ['mySet', 'myAttempt'].includes(turnOf(match, me.id));
        return (
          <Pressable key={match.id} accessibilityRole="button" onPress={() => router.push(`/match/${match.id}`)}>
            <Card>
              <Heading>{t('vs', { name: them.name ?? '?' })} · {lengthName(match.target_letters)}</Heading>
              <Body dim={!myTurn}>
                {t(myTurn ? 'yourTurn' : 'theirTurn')}
                {match.turn_seconds_left !== null ? ` · ${t('timeLeft', { time: clock(match.turn_seconds_left) })}` : ''}
              </Body>
            </Card>
          </Pressable>
        );
      })}

      <Heading>{t('openGames')}</Heading>
      {open.length === 0 && <Body dim>{t('noOpenGames')}</Body>}
      {open.map((game) => (
        <Card key={game.id}>
          <View style={[styles.row, { justifyContent: 'space-between' }]}>
            <Body>{game.player1_username} · {t(game.player1_stance)} · {lengthName(game.target_letters)}</Body>
            <Button small title={t('take')} onPress={() => take(game.id)} />
          </View>
        </Card>
      ))}
    </Screen>
  );
}
