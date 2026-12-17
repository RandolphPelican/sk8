import { useState } from 'react';
import { View } from 'react-native';
import { Body, Button, Field, styles } from './ui';
import { api, messageFor } from '../lib/api';
import { confirm } from '../lib/device';
import { t } from '../lib/i18n';

/** Report and block: Google Play requires both wherever you meet other players. */
export function PlayerActions({ userId, name, clipId, onBlocked }: {
  userId: string; name: string; clipId?: string; onBlocked?: () => void;
}) {
  const [writing, setWriting] = useState(false);
  const [reason, setReason] = useState('');
  const [note, setNote] = useState('');

  const send = async () => {
    try {
      await api.post('/moderation/report', { reported_user_id: userId, clip_id: clipId, reason });
      setWriting(false);
      setReason('');
      setNote(t('reportSent'));
    } catch (error) {
      setNote(messageFor(error));
    }
  };

  const block = async () => {
    if (!(await confirm(t('blockAsk', { name }), t('block'), t('cancel')))) return;
    try {
      await api.post(`/moderation/block/${userId}`);
      onBlocked?.();
    } catch (error) {
      setNote(messageFor(error));
    }
  };

  return (
    <View style={{ gap: 8 }}>
      <View style={styles.row}>
        <Button small kind="plain" title={t('report')} onPress={() => setWriting(!writing)} />
        {onBlocked && <Button small kind="danger" title={t('block')} onPress={block} />}
      </View>
      {writing && (
        <View style={{ gap: 8 }}>
          <Field placeholder={t('reportWhy')} value={reason} onChangeText={setReason} multiline maxLength={1000} />
          <Button small title={t('reportSend')} disabled={reason.trim().length < 3} onPress={send} />
        </View>
      )}
      {!!note && <Body dim>{note}</Body>}
    </View>
  );
}
