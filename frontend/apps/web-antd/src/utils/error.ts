function isRecord(value: unknown): value is Record<string, unknown> {
  return Boolean(value) && typeof value === 'object';
}

const API_ERROR_NOTICE_STATE = Symbol.for(
  'grid-backtest-foundation.api-error-notice',
);

type ApiErrorNoticeState = {
  handled: boolean;
  timer?: ReturnType<typeof setTimeout>;
};

function noticeCarrier(value: unknown): null | Record<PropertyKey, unknown> {
  if (
    (typeof value === 'object' && value !== null) ||
    typeof value === 'function'
  ) {
    return value as Record<PropertyKey, unknown>;
  }
  return null;
}

function noticeCandidates(error: unknown): unknown[] {
  const candidates = [error];
  if (isRecord(error) && isRecord(error.response)) {
    candidates.push(error.response.data);
  }
  return candidates;
}

function getNoticeState(value: unknown): ApiErrorNoticeState | undefined {
  const carrier = noticeCarrier(value);
  return carrier?.[API_ERROR_NOTICE_STATE] as ApiErrorNoticeState | undefined;
}

function setNoticeState(value: unknown, state: ApiErrorNoticeState): boolean {
  const carrier = noticeCarrier(value);
  if (!carrier) return false;
  try {
    Object.defineProperty(carrier, API_ERROR_NOTICE_STATE, {
      configurable: true,
      value: state,
    });
    return true;
  } catch {
    return false;
  }
}

function markNoticeStateHandled(
  state: ApiErrorNoticeState | undefined,
): boolean {
  if (!state) return false;
  state.handled = true;
  if (state.timer) {
    clearTimeout(state.timer);
    state.timer = undefined;
  }
  return true;
}

function firstErrorText(value: unknown): string {
  if (typeof value === 'string') return value;
  if (Array.isArray(value)) {
    const first = value[0];
    return typeof first === 'string' ? first : '';
  }
  if (value instanceof Error) return value.message;
  return '';
}

function extractPayloadMessage(data: unknown): string {
  if (typeof data === 'string') return data;
  if (Array.isArray(data)) return firstErrorText(data[0]);
  if (!isRecord(data)) return '';
  if (typeof data.detail === 'string' && data.detail) return data.detail;
  if (
    Array.isArray(data.non_field_errors) &&
    data.non_field_errors.length > 0
  ) {
    return firstErrorText(data.non_field_errors[0]);
  }
  const firstField = Object.keys(data)[0];
  if (!firstField) return '';
  const firstValue = data[firstField];
  const fieldMessage = firstErrorText(firstValue);
  return fieldMessage ? `${firstField}: ${fieldMessage}` : '';
}

function extractResponseMessage(error: unknown): string {
  if (!isRecord(error)) return '';
  const response = error.response;
  if (!isRecord(response)) return '';
  return extractPayloadMessage(response.data);
}

export function scheduleApiErrorNotice(
  error: unknown,
  notify: () => void,
  delay = 0,
): () => void {
  const existing = getNoticeState(error);
  if (existing?.timer) clearTimeout(existing.timer);

  const state = existing ?? { handled: false };
  state.handled = false;
  state.timer = setTimeout(() => {
    state.timer = undefined;
    if (!state.handled) notify();
  }, delay);

  if (!existing && !setNoticeState(error, state)) {
    return () => markNoticeStateHandled(state);
  }
  return () => markNoticeStateHandled(state);
}

export function markApiErrorHandled(error: unknown): boolean {
  return noticeCandidates(error).some((item) =>
    markNoticeStateHandled(getNoticeState(item)),
  );
}

export function extractErrorMessage(
  error: unknown,
  fallback = '加载失败',
): string {
  if (error instanceof Error && error.message) return error.message;
  if (isRecord(error)) {
    if (typeof error.message === 'string' && error.message)
      return error.message;
    if (typeof error.detail === 'string' && error.detail) return error.detail;
    const payloadMessage = extractPayloadMessage(error);
    if (payloadMessage) return payloadMessage;
  }
  return extractResponseMessage(error) || fallback;
}

export function getErrorMessage(error: unknown, fallback = '加载失败'): string {
  markApiErrorHandled(error);
  return extractErrorMessage(error, fallback);
}
