import { mount } from '@vue/test-utils';
import { defineComponent, h, nextTick, ref } from 'vue';

import { afterEach, describe, expect, it, vi } from 'vitest';

import { useAutoRefreshFilters } from './auto-refresh';

describe('useAutoRefreshFilters', () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it('marks older filter refresh requests as stale', async () => {
    vi.useFakeTimers();
    const guards: Array<() => boolean> = [];

    const Harness = defineComponent({
      setup() {
        const keyword = ref('initial');
        const refresh = useAutoRefreshFilters(
          () => keyword.value,
          (isLatest) => {
            guards.push(isLatest);
          },
          { debounce: 10 },
        );
        return { keyword, refresh };
      },
      render() {
        return h('button');
      },
    });

    const wrapper = mount(Harness);
    wrapper.vm.refresh();
    wrapper.vm.keyword = 'changed';
    await nextTick();
    vi.advanceTimersByTime(10);

    expect(guards).toHaveLength(2);
    expect(guards[0]?.()).toBe(false);
    expect(guards[1]?.()).toBe(true);
    wrapper.unmount();
    expect(guards[1]?.()).toBe(false);
  });
});
