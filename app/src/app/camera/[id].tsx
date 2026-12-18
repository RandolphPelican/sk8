import { useEffect, useRef, useState } from 'react';
import { AppState, BackHandler, Linking, StyleSheet, Text, View } from 'react-native';
import { router, useLocalSearchParams } from 'expo-router';
import { useAudioPlayer } from 'expo-audio';
import { CameraView, useCameraPermissions, useMicrophonePermissions } from 'expo-camera';
import { useKeepAwake } from 'expo-keep-awake';
import { SafeAreaView } from 'react-native-safe-area-context';
import { FilmingZone } from '../../components/FilmingZone';
import { Body, Button, color, Field, Screen, Title } from '../../components/ui';
import { Video } from '../../components/Video';
import { api, detailOf, mediaUrl, messageFor } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { keepTake, takeSize, uploadTake } from '../../lib/device';
import { clock, turnOf, type Clip, type Match } from '../../lib/game';
import { t } from '../../lib/i18n';
import { dropTake, loadTake, saveTake, type Take } from '../../lib/take';

type Phase = 'loading' | 'framing' | 'setup' | 'recording' | 'declare' | 'over';

/** The server refuses these for good: retrying the same take cannot work. */
const FINAL = ["Time's up", 'Match is', 'Not your turn'];

export default function Camera() {
  useKeepAwake();
  const { id } = useLocalSearchParams<{ id: string }>();
  const me = useAuth((s) => s.user)!;
  const config = useAuth((s) => s.config);
  const [cameraAccess, askCamera] = useCameraPermissions();
  const [micAccess, askMic] = useMicrophonePermissions();
  const camera = useRef<CameraView>(null);
  const beep = useAudioPlayer(require('../../../assets/beep.wav'));
  const go = useAudioPlayer(require('../../../assets/go.wav'));

  const [phase, setPhase] = useState<Phase>('loading');
  const [match, setMatch] = useState<Match | null>(null);
  const [facing, setFacing] = useState<'back' | 'front'>('back');
  const [ready, setReady] = useState(false);
  const [count, setCount] = useState(0);
  const [take, setTake] = useState<Take | null>(null);
  const [trickName, setTrickName] = useState('');
  const [error, setError] = useState('');
  const [turnEnds, setTurnEnds] = useState(0);
  const [now, setNow] = useState(Date.now());
  const upload = useRef<Promise<string> | null>(null);
  const clipId = useRef<string | null>(null); // the server's id for this take, once it has one
  const declared = useRef(false); // a declaration was sent, whether or not its answer arrived

  const leave = () => (router.canGoBack() ? router.back() : router.replace(`/match/${id}`));

  // Upload starts the moment the take exists, so declaring doesn't eat the clock.
  const send = (recorded: Take) => {
    const job = (async () => {
      const { data } = await api.post<{ clip_id: string; upload_url: string }>('/clips/upload/init', {
        match_id: recorded.matchId,
        duration_seconds: recorded.seconds,
        file_size_bytes: takeSize(recorded.uri),
      });
      clipId.current = data.clip_id;
      await uploadTake(recorded.uri, mediaUrl(data.upload_url));
      return data.clip_id;
    })();
    job.catch(() => {}); // reported when the player declares
    upload.current = job;
    return job;
  };

  useEffect(() => {
    (async () => {
      try {
        const { data } = await api.get<Match>(`/matches/${id}`);
        const turn = turnOf(data, me.id);
        if (turn !== 'mySet' && turn !== 'myAttempt') return leave();
        setMatch(data);
        setTurnEnds(Date.now() + (data.turn_seconds_left ?? 0) * 1000);
        const saved = await loadTake(data.id, data.last_activity);
        if (saved) {
          setTake(saved); // already filmed this turn: no second take
          send(saved);
          setPhase('declare');
        } else {
          setPhase('framing');
        }
      } catch (e) {
        setError(messageFor(e));
        setPhase('over');
      }
    })();
  }, [id]);

  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 500);
    return () => clearInterval(timer);
  }, []);

  // No walking away mid-take, and a phone call during setup just resets it.
  useEffect(() => {
    if (phase !== 'setup' && phase !== 'recording') return;
    const back = BackHandler.addEventListener('hardwareBackPress', () => true);
    const app = AppState.addEventListener('change', (state) => {
      if (state !== 'active' && phase === 'setup') setPhase('framing');
    });
    return () => {
      back.remove();
      app.remove();
    };
  }, [phase]);

  const record = async () => {
    setPhase('recording');
    setCount(config.camera_record_seconds);
    const started = Date.now();
    try {
      const result = await camera.current?.recordAsync({
        maxDuration: config.camera_record_seconds,
        maxFileSize: config.max_clip_size_mb * 1024 * 1024,
      });
      if (!result?.uri) throw new Error('nothing recorded');
      const elapsed = (Date.now() - started) / 1000;
      const recorded: Take = {
        matchId: match!.id,
        turn: match!.last_activity,
        uri: await keepTake(result.uri),
        seconds: Math.min(config.camera_record_seconds, Math.max(0.1, elapsed)),
      };
      await saveTake(recorded);
      setTake(recorded);
      send(recorded);
      setPhase('declare');
    } catch {
      setError(t('recordFailed'));
      setPhase('framing');
    }
  };

  useEffect(() => {
    if (phase !== 'setup') return;
    if (count === 0) {
      go.seekTo(0);
      go.play();
      record();
      return;
    }
    if (count <= 3) {
      beep.seekTo(0);
      beep.play();
    }
    const timer = setTimeout(() => setCount(count - 1), 1000);
    return () => clearTimeout(timer);
  }, [phase, count]);

  useEffect(() => {
    if (phase !== 'recording') return;
    const timer = setInterval(() => setCount((c) => Math.max(0, c - 1)), 1000);
    return () => clearInterval(timer);
  }, [phase]);

  /** On a bad connection a declaration can go through while its answer gets lost.
   * Sending the same take again would then count it twice, so look first. */
  const wentThrough = async () => {
    if (!declared.current || !clipId.current) return false;
    const { data } = await api.get<{ clips: Clip[] }>(`/clips/match/${id}`);
    return data.clips.some((clip) => clip.id === clipId.current);
  };

  const declare = async (landed: boolean) => {
    if (!take) return;
    setError('');
    try {
      if (!(await wentThrough())) {
        const sent = await (upload.current ?? send(take));
        declared.current = true;
        await api.post(`/clips/upload/complete/${sent}`, { landed, trick_name: trickName.trim() || null });
      }
    } catch (e) {
      upload.current = null; // the next try uploads again
      if (!(await wentThrough().catch(() => false))) {
        if (!FINAL.some((start) => detailOf(e).startsWith(start))) {
          return setError(`${t('sendFailed')} (${messageFor(e)})`);
        }
        await dropTake(take);
        setError(messageFor(e));
        return setPhase('over');
      }
    }
    await dropTake(take);
    leave();
  };

  const secondsLeft = (turnEnds - now) / 1000;
  const needed = config.camera_setup_seconds + config.camera_record_seconds + 20;

  if (phase === 'loading') return <Screen><Body dim>…</Body></Screen>;

  if (phase === 'over') {
    return (
      <Screen>
        <Body danger>{error}</Body>
        <Button title={t('back')} onPress={leave} />
      </Screen>
    );
  }

  if (phase === 'declare' && take) {
    const setting = match?.current_set_clip_id === null;
    return (
      <Screen>
        <Title>{t('didYouLand')}</Title>
        <Body dim>{t('oneTake')} · {t('timeLeft', { time: clock(secondsLeft) })}</Body>
        <Video url={take.uri} open />
        {setting && <Field placeholder={t('trickName')} value={trickName} onChangeText={setTrickName} maxLength={200} />}
        {!!error && <Body danger>{error}</Body>}
        <Button title={t('iLanded')} onPress={() => declare(true)} />
        <Button kind="danger" title={t(setting ? 'iBailedSet' : 'iBailedAttempt')} onPress={() => declare(false)} />
        <Button small kind="plain" title={t('back')} onPress={leave} />
      </Screen>
    );
  }

  if (!cameraAccess?.granted || !micAccess?.granted) {
    const blocked = cameraAccess?.canAskAgain === false || micAccess?.canAskAgain === false;
    return (
      <Screen>
        <Body>{t('permissionWhy')}</Body>
        <Button
          title={t(blocked ? 'openSettings' : 'allow')}
          onPress={async () => {
            if (blocked) return Linking.openSettings();
            await askCamera();
            await askMic();
          }}
        />
        <Button kind="plain" title={t('back')} onPress={leave} />
      </Screen>
    );
  }

  return (
    <View style={{ flex: 1, backgroundColor: 'black' }}>
      <CameraView
        ref={camera}
        style={StyleSheet.absoluteFill}
        mode="video"
        facing={facing}
        videoQuality="720p"
        videoBitrate={5_000_000}
        onCameraReady={() => setReady(true)}
        onMountError={(e) => setError(e.message)}
      />
      <FilmingZone />
      <SafeAreaView style={{ flex: 1, justifyContent: 'space-between', padding: 16 }}>
        <View style={overlay.panel}>
          <Body>{t('timeLeft', { time: clock(secondsLeft) })}</Body>
          {phase === 'framing' && <Body dim>{t('frameHint')}</Body>}
          {phase === 'framing' && secondsLeft < needed && <Body danger>{t('tight')}</Body>}
          {!!error && <Body danger>{error}</Body>}
        </View>

        {phase !== 'framing' && (
          <View style={{ alignItems: 'center', flex: 1, paddingTop: 24 }}>
            <Text style={overlay.count}>{phase === 'setup' ? count || t('go') : count}</Text>
            <Text style={[overlay.label, phase === 'recording' && { color: color.danger }]}>
              {phase === 'recording' ? `● ${t('recording')}` : t('getSet')}
            </Text>
          </View>
        )}

        <View style={{ gap: 8 }}>
          {phase === 'framing' && (
            <>
              <Button
                title={t('record', { setup: config.camera_setup_seconds })}
                disabled={!ready}
                onPress={() => {
                  setError('');
                  setCount(config.camera_setup_seconds);
                  setPhase('setup');
                }}
              />
              <View style={[overlay.panel, { gap: 8 }]}>
                <Button small kind="plain" title={t('flip')} onPress={() => setFacing(facing === 'back' ? 'front' : 'back')} />
                <Button small kind="plain" title={t('back')} onPress={leave} />
              </View>
            </>
          )}
          {phase === 'setup' && <Button kind="plain" title={t('cancel')} onPress={() => setPhase('framing')} />}
        </View>
      </SafeAreaView>
    </View>
  );
}

const overlay = StyleSheet.create({
  panel: { backgroundColor: 'rgba(0,0,0,0.55)', borderRadius: 10, padding: 10 },
  count: { color: color.accent, fontSize: 140, fontWeight: '900', textShadowColor: 'black', textShadowRadius: 12 },
  label: { color: color.text, fontSize: 22, fontWeight: '800', textShadowColor: 'black', textShadowRadius: 8 },
});
