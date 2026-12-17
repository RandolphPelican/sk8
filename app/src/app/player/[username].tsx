import { useEffect, useState } from 'react';
import { router, useLocalSearchParams } from 'expo-router';
import { PlayerActions } from '../../components/PlayerActions';
import { Back, Body, Card, Heading, Screen, Title } from '../../components/ui';
import { Video } from '../../components/Video';
import { api, messageFor, type User } from '../../lib/api';
import type { Clip } from '../../lib/game';
import { t } from '../../lib/i18n';

export default function Player() {
  const { username } = useLocalSearchParams<{ username: string }>();
  const [player, setPlayer] = useState<User | null>(null);
  const [highlights, setHighlights] = useState<Clip[]>([]);
  const [error, setError] = useState('');

  useEffect(() => {
    const path = `/users/${encodeURIComponent(username)}`;
    Promise.all([api.get<User>(path), api.get<{ clips: Clip[] }>(`${path}/highlights`)])
      .then(([profile, pins]) => {
        setPlayer(profile.data);
        setHighlights(pins.data.clips);
      })
      .catch((e) => setError(messageFor(e)));
  }, [username]);

  return (
    <Screen>
      <Back title={t('back')} onPress={() => router.back()} />
      {!!error && <Body danger>{error}</Body>}
      {player && (
        <>
          <Title>{player.username}</Title>
          <Body dim>
            {t(player.stance)} · {t('stats', { wins: player.wins, losses: player.losses, streak: player.current_streak })}
          </Body>
          <Heading>{t('highlights')}</Heading>
          {highlights.map((clip) => (
            <Card key={clip.id}>
              {!!clip.trick_name && <Body>{clip.trick_name}</Body>}
              <Video url={clip.video_url} />
              <PlayerActions userId={player.id} name={player.username} clipId={clip.id} />
            </Card>
          ))}
          <PlayerActions userId={player.id} name={player.username} onBlocked={() => router.dismissTo('/')} />
        </>
      )}
    </Screen>
  );
}
