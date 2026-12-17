import { getLocales } from 'expo-localization';
import { en, ja, type Key } from './strings';

export const language = getLocales()[0]?.languageCode === 'ja' ? 'ja' : 'en';
const table = language === 'ja' ? ja : en;

export function t(key: Key, values: Record<string, string | number> = {}): string {
  return table[key].replace(/\{(\w+)\}/g, (_, name) => String(values[name] ?? ''));
}
