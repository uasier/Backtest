import { beforeEach, describe, expect, it, vi } from 'vitest';

import { baseRequestClient, requestClient } from './request';

const mockContext = vi.hoisted(() => {
  const accessStore = {
    accessToken: 'access_token',
    isAccessChecked: true,
    refreshToken: 'refresh_token',
    setAccessToken: vi.fn(),
    setLoginExpired: vi.fn(),
    setRefreshToken: vi.fn(),
  };
  const authStore = {
    logout: vi.fn(),
  };
  const preferences = {
    app: {
      enableRefreshToken: true,
      locale: 'zh-CN',
      loginExpiredMode: 'modal',
    },
  };
  const instances: any[] = [];
  class MockRequestClient {
    options: Record<string, unknown>;
    requestInterceptors: any[] = [];
    responseInterceptors: any[] = [];

    constructor(options: Record<string, unknown>) {
      this.options = options;
      instances.push(this);
    }

    addRequestInterceptor(interceptor: any) {
      this.requestInterceptors.push(interceptor);
    }

    addResponseInterceptor(interceptor: any) {
      this.responseInterceptors.push(interceptor);
    }
  }

  const authenticateResponseInterceptorMock = vi.fn((config) => ({
    config,
    kind: 'auth',
  }));
  const errorMessageResponseInterceptorMock = vi.fn((handler) => ({
    handler,
    kind: 'error',
  }));
  const refreshTokenApiMock = vi.fn(async () => 'new_access_token');
  const resolveRequestErrorNoticeMock = vi.fn(() => ({
    displayMessage: '',
    level: 'error',
    shouldNotify: false,
    target: 'modal',
  }));
  const useAppConfigMock = vi.fn(() => ({
    apiURL: 'https://api.example.test',
  }));
  const useAccessStoreMock = vi.fn(() => accessStore);
  const useAuthStoreMock = vi.fn(() => authStore);
  const scheduleApiErrorNoticeMock = vi.fn();
  const messageWarningMock = vi.fn();
  const messageErrorMock = vi.fn();

  return {
    accessStore,
    authenticateResponseInterceptorMock,
    authStore,
    errorMessageResponseInterceptorMock,
    instances,
    messageErrorMock,
    messageWarningMock,
    MockRequestClient,
    preferences,
    refreshTokenApiMock,
    resolveRequestErrorNoticeMock,
    scheduleApiErrorNoticeMock,
    useAccessStoreMock,
    useAppConfigMock,
    useAuthStoreMock,
  };
});

vi.mock('@vben/hooks', () => ({
  useAppConfig: mockContext.useAppConfigMock,
}));

vi.mock('@vben/preferences', () => ({
  preferences: mockContext.preferences,
}));

vi.mock('@vben/request', () => ({
  RequestClient: mockContext.MockRequestClient,
  authenticateResponseInterceptor:
    mockContext.authenticateResponseInterceptorMock,
  errorMessageResponseInterceptor:
    mockContext.errorMessageResponseInterceptorMock,
}));

vi.mock('@vben/stores', () => ({
  useAccessStore: mockContext.useAccessStoreMock,
}));

vi.mock('ant-design-vue', () => ({
  message: {
    error: mockContext.messageErrorMock,
    warning: mockContext.messageWarningMock,
  },
}));

vi.mock('#/utils/error', () => ({
  scheduleApiErrorNotice: mockContext.scheduleApiErrorNoticeMock,
}));

vi.mock('#/store', () => ({
  useAuthStore: mockContext.useAuthStoreMock,
}));

vi.mock('./core', () => ({
  refreshTokenApi: mockContext.refreshTokenApiMock,
}));

vi.mock('./request-errors', () => ({
  resolveRequestErrorNotice: mockContext.resolveRequestErrorNoticeMock,
}));

describe('api/request', () => {
  beforeEach(() => {
    mockContext.accessStore.accessToken = 'access_token';
    mockContext.accessStore.refreshToken = 'refresh_token';
    mockContext.accessStore.isAccessChecked = true;
    mockContext.preferences.app.locale = 'zh-CN';
    mockContext.preferences.app.enableRefreshToken = true;
    mockContext.preferences.app.loginExpiredMode = 'modal';

    mockContext.accessStore.setAccessToken.mockReset();
    mockContext.accessStore.setRefreshToken.mockReset();
    mockContext.accessStore.setLoginExpired.mockReset();
    mockContext.authStore.logout.mockReset();
    mockContext.refreshTokenApiMock.mockClear();
  });

  it('初始化 requestClient/baseRequestClient 并挂载必要拦截器', () => {
    expect(mockContext.instances).toHaveLength(2);
    const apiClient = mockContext.instances[0];
    const baseClient = mockContext.instances[1];

    expect(requestClient).toBe(apiClient);
    expect(baseRequestClient).toBe(baseClient);
    expect(apiClient.options).toMatchObject({
      baseURL: 'https://api.example.test',
      responseReturn: 'body',
      timeout: 60_000,
    });
    expect(baseClient.options).toMatchObject({
      baseURL: 'https://api.example.test',
      responseReturn: 'body',
      timeout: 30_000,
    });
    expect(apiClient.requestInterceptors.length).toBe(1);
    expect(
      apiClient.responseInterceptors.some(
        (interceptor: any) => interceptor?.kind === 'auth',
      ),
    ).toBe(true);
    expect(
      apiClient.responseInterceptors.some(
        (interceptor: any) => interceptor?.kind === 'error',
      ),
    ).toBe(true);
    expect(baseClient.responseInterceptors).toHaveLength(1);
    expect(
      mockContext.authenticateResponseInterceptorMock,
    ).toHaveBeenCalledTimes(1);
    expect(
      mockContext.errorMessageResponseInterceptorMock,
    ).toHaveBeenCalledTimes(1);
  });

  it('请求拦截器会注入 Authorization 与 Accept-Language', async () => {
    const apiClient = mockContext.instances[0];
    const requestInterceptor = apiClient.requestInterceptors[0];
    const config = { headers: {} as Record<string, string> };

    const result = await requestInterceptor.fulfilled(config);

    expect(result.headers.Authorization).toBe('Bearer access_token');
    expect(result.headers['Accept-Language']).toBe('zh-CN');
  });

  it('401 处理逻辑可刷新 token 并支持登录过期模式切换', async () => {
    const authInterceptorArg =
      mockContext.authenticateResponseInterceptorMock.mock.calls[0]?.[0];

    await authInterceptorArg.doRefreshToken();
    expect(mockContext.refreshTokenApiMock).toHaveBeenCalledWith(
      'refresh_token',
    );
    expect(mockContext.accessStore.setAccessToken).toHaveBeenCalledWith(
      'new_access_token',
    );

    mockContext.preferences.app.loginExpiredMode = 'modal';
    await authInterceptorArg.doReAuthenticate();
    expect(mockContext.accessStore.setAccessToken).toHaveBeenCalledWith(null);
    expect(mockContext.accessStore.setRefreshToken).toHaveBeenCalledWith(null);
    expect(mockContext.accessStore.setLoginExpired).toHaveBeenCalledWith(true);
    expect(mockContext.authStore.logout).not.toHaveBeenCalled();

    mockContext.accessStore.setAccessToken.mockClear();
    mockContext.accessStore.setRefreshToken.mockClear();
    mockContext.accessStore.setLoginExpired.mockClear();

    mockContext.preferences.app.loginExpiredMode = 'redirect';
    await authInterceptorArg.doReAuthenticate();
    expect(mockContext.authStore.logout).toHaveBeenCalledTimes(1);
  });
});
