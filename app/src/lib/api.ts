import axios from 'axios';
import { t } from './i18n';
import type { Key } from './strings';

export const API_URL = (process.env.EXPO_PUBLIC_API_URL || 'https://sk8-pelican-api.fly.dev').replace(/\/+$/, '');

export const api = axios.create({ baseURL: `${API_URL}/api/v1`, timeout: 15000 });

/** A server testing without cloud storage hands out video links as paths on itself. */
export function mediaUrl(url: string): string {
  return url.startsWith('/') ? API_URL + url : url;
}

export type User = {
  id: string;
  username: string;
  stance: 'regular' | 'goofy';
  wins: number;
  losses: number;
  current_streak: number;
};

export type Config = {
  camera_setup_seconds: number;
  camera_record_seconds: number;
  max_clip_size_mb: number;
  min_age: number;
};

export const DEFAULT_CONFIG: Config = {
  camera_setup_seconds: 10,
  camera_record_seconds: 15,
  max_clip_size_mb: 60,
  min_age: 18,
};

const KNOWN: [string, Key][] = [
  ["Time's up", 'errTimeUp'],
  ['Match is', 'errMoved'],
  ['Not your turn', 'errMoved'],
  ['Username already', 'errUsername'],
  ['Email already', 'errEmail'],
  ['Incorrect username', 'errLogin'],
  ['Wrong password', 'errLogin'],
  ['Too many attempts', 'errMany'],
  ['Inactive user', 'errBanned'],
  ['Open game not found', 'errGameGone'],
  ['Video storage unavailable', 'errStorage'],
  ['Could not delete your videos', 'errStorage'],
];

export function detailOf(error: unknown): string {
  if (!axios.isAxiosError(error)) return '';
  const detail = error.response?.data?.detail;
  return typeof detail === 'string' ? detail : '';
}

export function messageFor(error: unknown): string {
  if (!axios.isAxiosError(error)) return t('errGeneric');
  // while testing, say which address the phone tried: the usual culprit
  if (!error.response) return __DEV__ ? `${t('offline')} (${API_URL})` : t('offline');
  if (error.response.status === 422) return t('errForm');
  const detail = detailOf(error);
  const known = KNOWN.find(([start]) => detail.startsWith(start));
  return known ? t(known[1]) : detail || t('errGeneric');
}
