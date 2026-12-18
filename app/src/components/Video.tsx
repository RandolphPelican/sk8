import { useState } from 'react';
import { useVideoPlayer, VideoView } from 'expo-video';
import { Button } from './ui';
import { mediaUrl } from '../lib/api';
import { t } from '../lib/i18n';

function Player({ url }: { url: string }) {
  const player = useVideoPlayer(mediaUrl(url), (p) => {
    p.loop = true;
    p.play();
  });
  return <VideoView player={player} style={{ width: '100%', aspectRatio: 3 / 4, borderRadius: 10 }} contentFit="contain" />;
}

/** Plays only when asked. The link is frozen at that moment because every refresh signs a new one. */
export function Video({ url, open = false }: { url: string; open?: boolean }) {
  const [playing, setPlaying] = useState<string | null>(open ? url : null);
  if (playing) return <Player url={playing} />;
  return <Button small kind="plain" title={`▶ ${t('watch')}`} onPress={() => setPlaying(url)} />;
}
