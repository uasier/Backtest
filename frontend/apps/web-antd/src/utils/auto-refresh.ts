import { onBeforeUnmount, watch } from 'vue';

interface AutoRefreshFiltersOptions {
  debounce?: number;
  reset?: () => void;
}

type LatestRequestGuard = () => boolean;

export function useAutoRefreshFilters(
  getSnapshot: () => unknown,
  refresh: (isLatest: LatestRequestGuard) => Promise<unknown> | unknown,
  options: AutoRefreshFiltersOptions = {},
) {
  const debounce = options.debounce ?? 300;
  let timer: ReturnType<typeof setTimeout> | undefined;
  let sequence = 0;

  function clearTimer() {
    if (!timer) return;
    clearTimeout(timer);
    timer = undefined;
  }

  function runNow() {
    clearTimer();
    sequence += 1;
    const requestSequence = sequence;
    options.reset?.();
    void refresh(() => requestSequence === sequence);
  }

  const stop = watch(getSnapshot, () => {
    clearTimer();
    timer = setTimeout(runNow, debounce);
  });

  onBeforeUnmount(() => {
    clearTimer();
    sequence += 1;
    stop();
  });

  return runNow;
}
