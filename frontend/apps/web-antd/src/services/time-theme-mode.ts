type TimeThemeMode = 'dark' | 'light';
type TimeThemePreference = 'auto' | 'never';

type CookieTarget = {
  cookie: string;
};

type PromptStorage = Pick<Storage, 'getItem' | 'setItem'>;

const DARK_START_HOUR = 18;
const LIGHT_START_HOUR = 6;
const COOKIE_MAX_AGE_SECONDS = 60 * 60 * 24 * 365;
const SWITCH_TIMER_BUFFER_MS = 1000;

const TIME_THEME_PREFERENCE_COOKIE = 'grid_backtest_foundation_time_theme';
const TIME_THEME_PROMPT_DISMISSED_KEY =
  'grid-backtest-foundation:time-theme-prompt-dismissed';

function atHour(date: Date, hour: number) {
  const result = new Date(date);
  result.setHours(hour, 0, 0, 0);
  return result;
}

function cookieTarget(): CookieTarget | null {
  return typeof document === 'undefined' ? null : document;
}

function cookieText() {
  return cookieTarget()?.cookie ?? '';
}

function isSecureProtocol() {
  return typeof window !== 'undefined' && window.location.protocol === 'https:';
}

function safeDecodeCookieValue(value: string) {
  try {
    return decodeURIComponent(value);
  } catch {
    return value;
  }
}

function readCookieValue(name: string, cookies = cookieText()) {
  const encodedName = `${encodeURIComponent(name)}=`;

  for (const part of cookies.split(';')) {
    const item = part.trim();
    if (!item.startsWith(encodedName)) {
      continue;
    }

    return safeDecodeCookieValue(item.slice(encodedName.length));
  }

  return null;
}

function safeSessionStorage(): null | PromptStorage {
  try {
    return typeof window === 'undefined' ? null : window.sessionStorage;
  } catch {
    return null;
  }
}

function dateKey(date: Date) {
  const year = date.getFullYear();
  const month = `${date.getMonth() + 1}`.padStart(2, '0');
  const day = `${date.getDate()}`.padStart(2, '0');
  const hour = `${date.getHours()}`.padStart(2, '0');
  return `${year}-${month}-${day}T${hour}`;
}

function getPromptPeriodStart(now: Date, theme: TimeThemeMode) {
  const result = new Date(now);
  result.setMinutes(0, 0, 0);

  if (theme === 'light') {
    result.setHours(LIGHT_START_HOUR);
    return result;
  }

  if (now.getHours() < LIGHT_START_HOUR) {
    result.setDate(result.getDate() - 1);
  }
  result.setHours(DARK_START_HOUR);
  return result;
}

function resolveTimeThemePromptSignature(
  now = new Date(),
  theme = resolveTimeThemeMode(now),
) {
  return `${theme}:${dateKey(getPromptPeriodStart(now, theme))}`;
}

function buildTimeThemePreferenceCookie(
  preference: TimeThemePreference,
  secure = isSecureProtocol(),
) {
  const parts = [
    `${encodeURIComponent(TIME_THEME_PREFERENCE_COOKIE)}=${encodeURIComponent(
      preference,
    )}`,
    `Max-Age=${COOKIE_MAX_AGE_SECONDS}`,
    'Path=/',
    'SameSite=Lax',
  ];

  if (secure) {
    parts.push('Secure');
  }

  return parts.join('; ');
}

function readTimeThemePreference(cookies = cookieText()) {
  const value = readCookieValue(TIME_THEME_PREFERENCE_COOKIE, cookies);
  return value === 'auto' || value === 'never' ? value : null;
}

function writeTimeThemePreference(
  preference: TimeThemePreference,
  target = cookieTarget(),
) {
  if (!target) {
    return;
  }

  target.cookie = buildTimeThemePreferenceCookie(preference);
}

function resolveTimeThemeMode(now = new Date()): TimeThemeMode {
  const hour = now.getHours();
  return hour >= DARK_START_HOUR || hour < LIGHT_START_HOUR ? 'dark' : 'light';
}

function getNextTimeThemeSwitchAt(now = new Date()) {
  const todayLightStart = atHour(now, LIGHT_START_HOUR);
  const todayDarkStart = atHour(now, DARK_START_HOUR);

  if (now < todayLightStart) {
    return todayLightStart;
  }

  if (now < todayDarkStart) {
    return todayDarkStart;
  }

  const tomorrowLightStart = atHour(now, LIGHT_START_HOUR);
  tomorrowLightStart.setDate(tomorrowLightStart.getDate() + 1);
  return tomorrowLightStart;
}

function getMillisecondsUntilNextTimeThemeSwitch(now = new Date()) {
  const delay = getNextTimeThemeSwitchAt(now).getTime() - now.getTime();
  return Math.max(SWITCH_TIMER_BUFFER_MS, delay + SWITCH_TIMER_BUFFER_MS);
}

function dismissTimeThemePrompt(
  now = new Date(),
  theme = resolveTimeThemeMode(now),
  storage = safeSessionStorage(),
) {
  storage?.setItem(
    TIME_THEME_PROMPT_DISMISSED_KEY,
    resolveTimeThemePromptSignature(now, theme),
  );
}

function wasTimeThemePromptDismissed(
  now = new Date(),
  theme = resolveTimeThemeMode(now),
  storage = safeSessionStorage(),
) {
  return (
    storage?.getItem(TIME_THEME_PROMPT_DISMISSED_KEY) ===
    resolveTimeThemePromptSignature(now, theme)
  );
}

function shouldPromptTimeThemeSwitch({
  cookies = cookieText(),
  currentTheme,
  now = new Date(),
  storage = safeSessionStorage(),
}: {
  cookies?: string;
  currentTheme: TimeThemeMode;
  now?: Date;
  storage?: null | PromptStorage;
}) {
  if (readTimeThemePreference(cookies)) {
    return false;
  }

  const recommendedTheme = resolveTimeThemeMode(now);
  if (currentTheme === recommendedTheme) {
    return false;
  }

  return !wasTimeThemePromptDismissed(now, recommendedTheme, storage);
}

function applyPersistedTimeThemePreference(
  applyTheme: (theme: TimeThemeMode) => void,
  now = new Date(),
  cookies = cookieText(),
) {
  if (readTimeThemePreference(cookies) !== 'auto') {
    return null;
  }

  const theme = resolveTimeThemeMode(now);
  applyTheme(theme);
  return theme;
}

export {
  applyPersistedTimeThemePreference,
  buildTimeThemePreferenceCookie,
  dismissTimeThemePrompt,
  getMillisecondsUntilNextTimeThemeSwitch,
  getNextTimeThemeSwitchAt,
  readTimeThemePreference,
  resolveTimeThemeMode,
  shouldPromptTimeThemeSwitch,
  TIME_THEME_PREFERENCE_COOKIE,
  TIME_THEME_PROMPT_DISMISSED_KEY,
  writeTimeThemePreference,
};

export type { TimeThemeMode, TimeThemePreference };
