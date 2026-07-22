import { extractErrorMessage } from '#/utils/error';

export type ApiErrorMessageMode = 'global' | 'none' | 'page' | 'silent';

export type ApiErrorNoticeLevel = 'error' | 'warning';

export type ResolvedApiErrorNotice = {
  displayMessage: string;
  level: ApiErrorNoticeLevel;
  shouldNotify: boolean;
  target: unknown;
};

type RequestErrorConfig = {
  errorMessageMode?: unknown;
};

type RequestErrorLike = {
  config?: RequestErrorConfig;
  message?: unknown;
  response?: {
    config?: RequestErrorConfig;
    data?: unknown;
  };
};

function isRecord(value: unknown): value is Record<PropertyKey, unknown> {
  return Boolean(value) && typeof value === 'object';
}

function responseData(error: unknown): unknown {
  return (error as RequestErrorLike)?.response?.data;
}

function responseStatus(error: unknown): number | undefined {
  return (error as RequestErrorLike & { response?: { status?: number } })
    ?.response?.status;
}

function requestConfig(error: unknown): RequestErrorConfig | undefined {
  const source = error as RequestErrorLike;
  return source?.config ?? source?.response?.config;
}

function normalizeMode(value: unknown): ApiErrorMessageMode {
  if (value === 'none' || value === 'page' || value === 'silent') return value;
  return 'global';
}

function defineNonEnumerableMessage(target: unknown, message: string): void {
  if (!isRecord(target) || !message) return;
  try {
    Object.defineProperty(target, 'message', {
      configurable: true,
      value: message,
    });
  } catch {
    target.message = message;
  }
}

export function requestErrorMessageMode(error: unknown): ApiErrorMessageMode {
  return normalizeMode(requestConfig(error)?.errorMessageMode);
}

export function isTransientRequestError(error: unknown): boolean {
  const source = error as RequestErrorLike;
  const text = `${source?.message || ''} ${String(error || '')}`;
  return (
    !source?.response &&
    (text.includes('Network Error') || text.includes('timeout'))
  );
}

export function requestErrorNoticeTarget(error: unknown): unknown {
  const data = responseData(error);
  return isRecord(data) ? data : error;
}

export function assignRequestErrorMessage(
  error: unknown,
  message: string,
): void {
  if (!message) return;
  defineNonEnumerableMessage(error, message);
  defineNonEnumerableMessage(responseData(error), message);
}

function isLoginExpiredError(error: unknown): boolean {
  const data = responseData(error);
  if (!isRecord(data)) return false;
  const code = data.code;
  return (
    responseStatus(error) === 401 &&
    (code === 'database_changed' ||
      code === 'login_expired' ||
      code === 'user_identity_changed')
  );
}

export function resolveRequestErrorNotice(
  fallbackMessage: string,
  error: unknown,
): ResolvedApiErrorNotice {
  const mode = requestErrorMessageMode(error);
  let displayMessage = extractErrorMessage(
    requestErrorNoticeTarget(error),
    fallbackMessage,
  );
  if (isTransientRequestError(error)) {
    displayMessage = fallbackMessage;
  }
  if (isLoginExpiredError(error)) {
    displayMessage = '登录信息已失效，请重新登录';
  }

  assignRequestErrorMessage(error, displayMessage);

  return {
    displayMessage,
    level: 'error',
    shouldNotify: mode === 'global',
    target: requestErrorNoticeTarget(error),
  };
}
