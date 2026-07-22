import { describe, expect, it, vi } from 'vitest';

import {
  applyPersistedTimeThemePreference,
  buildTimeThemePreferenceCookie,
  dismissTimeThemePrompt,
  getMillisecondsUntilNextTimeThemeSwitch,
  getNextTimeThemeSwitchAt,
  readTimeThemePreference,
  resolveTimeThemeMode,
  shouldPromptTimeThemeSwitch,
  TIME_THEME_PREFERENCE_COOKIE,
} from './time-theme-mode';

function dateAt(hour: number, minute = 0) {
  return new Date(2026, 4, 25, hour, minute, 0, 0);
}

function createPromptStorage() {
  const values = new Map<string, string>();
  return {
    getItem: (key: string) => values.get(key) ?? null,
    setItem: (key: string, value: string) => values.set(key, value),
  };
}

describe('time-theme-mode', () => {
  it('按 06:00 和 18:00 作为亮色/暗色分界', () => {
    expect(resolveTimeThemeMode(dateAt(5, 59))).toBe('dark');
    expect(resolveTimeThemeMode(dateAt(6))).toBe('light');
    expect(resolveTimeThemeMode(dateAt(17, 59))).toBe('light');
    expect(resolveTimeThemeMode(dateAt(18))).toBe('dark');
  });

  it('计算下一次按时间切换的边界点', () => {
    expect(getNextTimeThemeSwitchAt(dateAt(5, 30))).toEqual(dateAt(6));
    expect(getNextTimeThemeSwitchAt(dateAt(10))).toEqual(dateAt(18));
    expect(getNextTimeThemeSwitchAt(dateAt(18))).toEqual(
      new Date(2026, 4, 26, 6, 0, 0, 0),
    );
  });

  it('给切换定时器增加缓冲时间，避免边界秒重复命中', () => {
    expect(getMillisecondsUntilNextTimeThemeSwitch(dateAt(17, 59))).toBe(
      61_000,
    );
  });

  it('只识别有效的主题策略 Cookie', () => {
    expect(
      readTimeThemePreference(`${TIME_THEME_PREFERENCE_COOKIE}=auto; foo=bar`),
    ).toBe('auto');
    expect(
      readTimeThemePreference(`${TIME_THEME_PREFERENCE_COOKIE}=never`),
    ).toBe('never');
    expect(
      readTimeThemePreference(`${TIME_THEME_PREFERENCE_COOKIE}=later`),
    ).toBe(null);
  });

  it('生成会随请求发送给服务端的持久 Cookie', () => {
    expect(buildTimeThemePreferenceCookie('auto', true)).toBe(
      `${TIME_THEME_PREFERENCE_COOKIE}=auto; Max-Age=31536000; Path=/; SameSite=Lax; Secure`,
    );
  });

  it('没有持久策略且当前主题与推荐主题不一致时才提示', () => {
    expect(
      shouldPromptTimeThemeSwitch({
        currentTheme: 'dark',
        now: dateAt(10),
        storage: createPromptStorage(),
      }),
    ).toBe(true);
    expect(
      shouldPromptTimeThemeSwitch({
        currentTheme: 'light',
        now: dateAt(10),
        storage: createPromptStorage(),
      }),
    ).toBe(false);
    expect(
      shouldPromptTimeThemeSwitch({
        cookies: `${TIME_THEME_PREFERENCE_COOKIE}=auto`,
        currentTheme: 'dark',
        now: dateAt(10),
        storage: createPromptStorage(),
      }),
    ).toBe(false);
  });

  it('本次不切换后，同一时间段内不重复提示', () => {
    const storage = createPromptStorage();

    dismissTimeThemePrompt(dateAt(10), 'light', storage);

    expect(
      shouldPromptTimeThemeSwitch({
        currentTheme: 'dark',
        now: dateAt(10, 30),
        storage,
      }),
    ).toBe(false);
    expect(
      shouldPromptTimeThemeSwitch({
        currentTheme: 'light',
        now: dateAt(18),
        storage,
      }),
    ).toBe(true);
  });

  it('自动策略存在时会立即应用当前时间推荐主题', () => {
    const applyTheme = vi.fn();

    expect(
      applyPersistedTimeThemePreference(
        applyTheme,
        dateAt(10),
        `${TIME_THEME_PREFERENCE_COOKIE}=auto`,
      ),
    ).toBe('light');
    expect(applyTheme).toHaveBeenCalledWith('light');
  });
});
