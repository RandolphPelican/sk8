// Pure game helpers: no React, no Expo, so they can be tested in plain Node.

export type Match = {
  id: string;
  player1_id: string;
  player2_id: string | null;
  player1_username: string | null;
  player2_username: string | null;
  mode: 'normal' | 'long';
  status: 'pending' | 'active' | 'completed' | 'abandoned';
  target_letters: number;
  current_turn_user_id: string | null;
  current_set_clip_id: string | null;
  player1_letters: number;
  player2_letters: number;
  winner_id: string | null;
  last_activity: string;
  turn_seconds_left: number | null;
};

export type Clip = {
  id: string;
  match_id: string;
  user_id: string;
  clip_type: 'trick_set' | 'trick_match';
  declared_landed: boolean | null;
  video_url: string;
  trick_name: string | null;
  is_highlight: boolean;
  uploaded_at: string;
};

export function word(target: number): string[] {
  return target === 3 ? ['S', 'K', '8'] : ['S', 'K', 'A', 'T', 'E'];
}

export function sides(match: Match, myId: string) {
  const mine = match.player1_id === myId;
  return {
    me: {
      id: myId,
      name: mine ? match.player1_username : match.player2_username,
      letters: mine ? match.player1_letters : match.player2_letters,
    },
    them: {
      id: mine ? match.player2_id : match.player1_id,
      name: mine ? match.player2_username : match.player1_username,
      letters: mine ? match.player2_letters : match.player1_letters,
    },
  };
}

export type Turn = 'waiting' | 'mySet' | 'myAttempt' | 'theirSet' | 'theirAttempt' | 'won' | 'lost' | 'ended';

export function turnOf(match: Match, myId: string): Turn {
  if (match.status === 'pending') return 'waiting';
  if (match.status === 'completed') return match.winner_id === myId ? 'won' : 'lost';
  if (match.status === 'abandoned') return 'ended';
  const attempt = match.current_set_clip_id !== null;
  if (match.current_turn_user_id === myId) return attempt ? 'myAttempt' : 'mySet';
  return attempt ? 'theirAttempt' : 'theirSet';
}

export function clock(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds));
  if (s >= 3600) return `${Math.floor(s / 3600)}h ${Math.floor((s % 3600) / 60)}m`;
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
}
