// A recorded take is remembered until it is sent, so closing the app is not a retake.
import { discardTake, secure, takeSize } from './device';

export type Take = { matchId: string; turn: string; uri: string; seconds: number };

const key = (matchId: string) => `sk8.take.${matchId}`;

export async function saveTake(take: Take): Promise<void> {
  await secure.set(key(take.matchId), JSON.stringify(take));
}

/** The take for this turn, if there is one. Takes from earlier turns are thrown away. */
export async function loadTake(matchId: string, turn: string): Promise<Take | null> {
  const raw = await secure.get(key(matchId));
  if (!raw) return null;
  const take = JSON.parse(raw) as Take;
  if (take.turn === turn && takeSize(take.uri) > 0) return take;
  await dropTake(take);
  return null;
}

export async function dropTake(take: Take): Promise<void> {
  discardTake(take.uri);
  await secure.remove(key(take.matchId));
}
