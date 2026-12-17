import { useCallback, useRef } from 'react';
import { AppState } from 'react-native';
import { useFocusEffect } from 'expo-router';

/** Run `task` now and every `ms` while the screen is showing and the app is open. */
export function usePoll(task: () => Promise<unknown> | unknown, ms = 3000) {
  const latest = useRef(task);
  latest.current = task;

  useFocusEffect(
    useCallback(() => {
      let stopped = false;
      let timer: ReturnType<typeof setTimeout>;
      const tick = async () => {
        clearTimeout(timer);
        if (AppState.currentState === 'active') {
          try {
            await latest.current();
          } catch {
            // the next tick tries again
          }
        }
        if (!stopped) timer = setTimeout(tick, ms);
      };
      tick();
      return () => {
        stopped = true;
        clearTimeout(timer);
      };
    }, [ms]),
  );
}
