import { useEffect, useRef, useState } from 'react';
import { Text, View } from 'react-native';
import { router, useLocalSearchParams } from 'expo-router';
import { PlayerActions } from '../../components/PlayerActions';
import { Back, Body, Button, Card, color, Heading, Screen, styles } from '../../components/ui';
import { Video } from '../../components/Video';
import { api, messageFor } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { confirm } from '../../lib/device';
import { clock, sides, turnOf, word, type Clip, type Match } from '../../lib/game';
import { t } from '../../lib/i18n';
import { usePoll } from '../../lib/usePoll';

const CLIP_LINKS_FRESH_FOR = 60 * 60 * 1000;

function Letters({ name, letters, target, onPress }: { name: string; letters: number; target: number; onPress?: () => void }) {
  return (
    <View style={{ flex: 1, alignItems: 'center', gap: 4 }}>
      <Text onPress={onPress} style={[styles.text, onPress && { textDecorationLine: 'underline' }]}>{name}</Text>
      <Text style={{ fontSize: target === 3 ? 40 : 28, fontWeight: '900' }} accessibilityLabel={`${name}: ${letters}/${target}`}>
        {word(target).map((letter, i) => (
          <Text key={i} style={{ color: i < letters ? color.danger : color.line }}>{letter}</Text>
        ))}
      </Text>
    </View>
  );
}

export default function MatchScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const me = useAuth((s) => s.user)!;
  const [match, setMatch] = useState<Match | null>(null);
  const [clips, setClips] = useState<Clip[]>([]);
  const [deadline, setDeadline] = useState<number | null>(null);
  const [now, setNow] = useState(Date.now());
  const [error, setError] = useState('');
  const seen = useRef('');
  const fetchedAt = useRef(0);

  const load = async () => {
    try {
      const { data } = await api.get<Match>(`/matches/${id}`);
      setMatch(data);
      setDeadline(data.turn_seconds_left === null ? null : Date.now() + data.turn_seconds_left * 1000);
      const version = `${data.last_activity}|${data.status}`;
      // video links expire after a few hours; an async game can sit open longer
      if (version !== seen.current || Date.now() - fetchedAt.current > CLIP_LINKS_FRESH_FOR) {
        const feed = await api.get<{ clips: Clip[] }>(`/clips/match/${id}`);
        setClips(feed.data.clips);
        seen.current = version;
        fetchedAt.current = Date.now();
      }
      setError('');
    } catch (e) {
      setError(messageFor(e));
    }
  };
  usePoll(load);

  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);

  const back = <Back title={t('back')} onPress={() => router.dismissTo('/')} />;
  if (!match) return <Screen>{back}{!!error && <Body danger>{error}</Body>}</Screen>;

  const { me: mine, them } = sides(match, me.id);
  const turn = turnOf(match, me.id);
  const name = them.name ?? '?';
  const myTurn = turn === 'mySet' || turn === 'myAttempt';
  const trick = clips.find((c) => c.id === match.current_set_clip_id);
  const left = deadline === null ? null : (deadline - now) / 1000;

  const forfeit = async () => {
    if (!(await confirm(t('forfeitAsk'), t('forfeit'), t('cancel')))) return;
    try {
      await api.post(`/matches/${id}/forfeit`);
      await load();
    } catch (e) {
      setError(messageFor(e));
    }
  };

  const togglePin = async (clip: Clip) => {
    try {
      const request = clip.is_highlight ? api.delete : api.post;
      const { data } = await request<Clip>(`/clips/${clip.id}/highlight`);
      setClips((all) => all.map((c) => (c.id === clip.id ? { ...c, is_highlight: data.is_highlight } : c)));
    } catch (e) {
      setError(messageFor(e));
    }
  };

  return (
    <Screen>
      {back}
      <View style={[styles.row, { flexWrap: 'nowrap' }]}>
        <Letters name={t('you')} letters={mine.letters} target={match.target_letters} />
        <Letters
          name={name}
          letters={them.letters}
          target={match.target_letters}
          onPress={them.id ? () => router.push(`/player/${name}`) : undefined}
        />
      </View>

      <Card>
        <Heading>{t(turn === 'waiting' ? 'waitingOpponent' : turn, { name })}</Heading>
        {left !== null && <Body dim={!myTurn} danger={myTurn && left < 45}>{t('timeLeft', { time: clock(left) })}</Body>}
        {turn === 'myAttempt' && trick && (
          <>
            <Body>{t('watchTheirs')}{trick.trick_name ? `: ${trick.trick_name}` : ''}</Body>
            <Video key={trick.id} url={trick.video_url} />
          </>
        )}
        {myTurn && <Button title={t('film')} onPress={() => router.push(`/camera/${match.id}`)} />}
      </Card>
      {!!error && <Body danger>{error}</Body>}

      <Heading>{t('clips')}</Heading>
      {clips.length === 0 && <Body dim>{t('noClips')}</Body>}
      {[...clips].reverse().map((clip) => {
        const own = clip.user_id === me.id;
        return (
          <Card key={clip.id}>
            <Body>
              {own ? t('you') : name} · {t(clip.clip_type === 'trick_set' ? 'set' : 'attempt')} ·{' '}
              <Text style={{ color: clip.declared_landed ? color.accent : color.danger }}>
                {t(clip.declared_landed ? 'landed' : 'bailed')}
              </Text>
              {clip.trick_name ? ` · ${clip.trick_name}` : ''}
            </Body>
            <Video url={clip.video_url} />
            {own ? (
              <Button small kind="plain" title={t(clip.is_highlight ? 'unpin' : 'pin')} onPress={() => togglePin(clip)} />
            ) : (
              <PlayerActions userId={clip.user_id} name={name} clipId={clip.id} />
            )}
          </Card>
        );
      })}

      {them.id && <PlayerActions userId={them.id} name={name} onBlocked={() => router.dismissTo('/')} />}
      {match.status === 'active' && <Button kind="danger" title={t('forfeit')} onPress={forfeit} />}
    </Screen>
  );
}
