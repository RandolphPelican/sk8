import { create } from 'zustand';
import { api, detailOf, DEFAULT_CONFIG, type Config, type User } from './api';
import { secure } from './device';

const TOKEN = 'sk8.token';

type Auth = {
  ready: boolean;
  user: User | null;
  config: Config;
  start: () => Promise<void>;
  signIn: (path: 'login' | 'register', body: object) => Promise<void>;
  refresh: () => Promise<void>;
  /** `leaving`: the player chose to log out, so this phone stops getting their notifications. */
  signOut: (leaving?: boolean) => Promise<void>;
};

function applyToken(token: string | null) {
  if (token) api.defaults.headers.common.Authorization = `Bearer ${token}`;
  else delete api.defaults.headers.common.Authorization;
}

export const useAuth = create<Auth>((set, get) => ({
  ready: false,
  user: null,
  config: DEFAULT_CONFIG,
  start: async () => {
    api.get<Config>('/config').then((r) => set({ config: r.data })).catch(() => {});
    const token = await secure.get(TOKEN).catch(() => null);
    if (token) {
      applyToken(token);
      try {
        await get().refresh();
      } catch {
        // offline at launch: stay signed out on screen but keep the token
      }
    }
    set({ ready: true });
  },
  signIn: async (path, body) => {
    const { data } = await api.post<{ access_token: string }>(`/auth/${path}`, body);
    await secure.set(TOKEN, data.access_token);
    applyToken(data.access_token);
    await get().refresh();
  },
  refresh: async () => {
    const { data } = await api.get<User>('/auth/me');
    set({ user: data });
  },
  signOut: async (leaving = false) => {
    if (leaving) await api.delete('/users/push-token').catch(() => {});
    applyToken(null);
    await secure.remove(TOKEN);
    set({ user: null });
  },
}));

// An expired token, a ban or a deleted account signs you out.
api.interceptors.response.use(undefined, (error) => {
  const expired = error.response?.status === 401 && !error.config?.url?.startsWith('/auth/login');
  if (expired || detailOf(error) === 'Inactive user') useAuth.getState().signOut();
  return Promise.reject(error);
});
