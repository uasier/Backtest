import { afterEach, describe, expect, it, vi } from 'vitest';

import { getErrorMessage, scheduleApiErrorNotice } from './error';

afterEach(() => {
  vi.useRealTimers();
});

describe('getErrorMessage', () => {
  it('uses error message first', () => {
    expect(getErrorMessage(new Error('boom'), 'fallback')).toBe('boom');
  });

  it('extracts drf detail', () => {
    expect(
      getErrorMessage(
        { response: { data: { detail: '接口失败' } } },
        'fallback',
      ),
    ).toBe('接口失败');
  });

  it('extracts field error', () => {
    expect(
      getErrorMessage(
        { response: { data: { name: ['名称不能为空'] } } },
        'fallback',
      ),
    ).toBe('name: 名称不能为空');
  });

  it('falls back when response is missing', () => {
    expect(getErrorMessage({}, 'fallback')).toBe('fallback');
  });

  it('cancels pending global notice when page reads the message', () => {
    vi.useFakeTimers();
    const error = { detail: '接口失败' };
    const notify = vi.fn();

    scheduleApiErrorNotice(error, notify, 1);

    expect(getErrorMessage(error, 'fallback')).toBe('接口失败');
    vi.advanceTimersByTime(1);

    expect(notify).not.toHaveBeenCalled();
  });

  it('keeps global notice when no page handles the error', () => {
    vi.useFakeTimers();
    const error = { detail: '接口失败' };
    const notify = vi.fn();

    scheduleApiErrorNotice(error, notify, 1);
    vi.advanceTimersByTime(1);

    expect(notify).toHaveBeenCalledTimes(1);
  });
});
