/**
 * 网格回测前端请求层。
 * 适配 backend（Django + DRF + SimpleJWT）的响应格式：
 * - 列表：{count, next, previous, results}
 * - 详情：原始对象
 * - 错误：{detail: "..."} 或 {<field>: ["..."], ...}（含 non_field_errors）
 * - 鉴权：JWT，Authorization: Bearer <access>，401 触发 refresh
 */
import type {
  RequestClientOptions,
  ResponseInterceptorConfig,
} from '@vben/request';

import { useAppConfig } from '@vben/hooks';
import { preferences } from '@vben/preferences';
import {
  authenticateResponseInterceptor,
  errorMessageResponseInterceptor,
  RequestClient,
} from '@vben/request';
import { useAccessStore } from '@vben/stores';

import { message } from 'ant-design-vue';

import { useAuthStore } from '#/store';
import { scheduleApiErrorNotice } from '#/utils/error';

import { refreshTokenApi } from './core';
import { resolveRequestErrorNotice } from './request-errors';

const { apiURL } = useAppConfig(import.meta.env, import.meta.env.PROD);
const API_REQUEST_TIMEOUT = 60_000;
const API_BASE_REQUEST_TIMEOUT = 30_000;

/**
 * 自定义响应解包：替代 vben 默认的 defaultResponseInterceptor
 * - responseReturn === 'raw'：返回完整 AxiosResponse
 * - 其他（含 'body' / 'data' / 未指定）：直接返回 response.data，因为 backend
 *   不使用 {code, data} 的统一包裹结构，而是 DRF 原生响应
 */
function drfBodyInterceptor(): ResponseInterceptorConfig {
  return {
    fulfilled: (response) => {
      const { config, data, status } = response;
      if (config.responseReturn === 'raw') return response;
      if (status >= 200 && status < 400) return data;
      throw Object.assign({}, response, { response });
    },
  };
}

function cacheTraceId(response: any) {
  const traceId = response?.headers?.['x-trace-id'];
  if (traceId) {
    (window as any).__lastTraceId = traceId;
  }
}

function attachFrontendLocationHeaders(headers: Record<string, any>) {
  if (typeof window === 'undefined') return;
  headers['X-Frontend-Origin'] = window.location.origin;
  headers['X-Frontend-Path'] =
    `${window.location.pathname}${window.location.search}${window.location.hash}`;
}

function createRequestClient(baseURL: string, options?: RequestClientOptions) {
  const client = new RequestClient({
    timeout: API_REQUEST_TIMEOUT,
    ...options,
    baseURL,
  });

  /**
   * 重新认证：清空 token 并跳登录页（或弹出登录态过期 modal）
   */
  async function doReAuthenticate() {
    console.warn('Access token or refresh token is invalid or expired.');
    const accessStore = useAccessStore();
    const authStore = useAuthStore();
    accessStore.setAccessToken(null);
    accessStore.setRefreshToken(null);
    if (
      preferences.app.loginExpiredMode === 'modal' &&
      accessStore.isAccessChecked
    ) {
      accessStore.setLoginExpired(true);
    } else {
      await authStore.logout();
    }
  }

  /**
   * 刷新 token：调用 backend 的 /api/auth/refresh/，body 必须传当前 refresh token
   */
  async function doRefreshToken() {
    const accessStore = useAccessStore();
    const newAccess = await refreshTokenApi(accessStore.refreshToken ?? '');
    accessStore.setAccessToken(newAccess);
    return newAccess;
  }

  function formatToken(token: null | string) {
    return token ? `Bearer ${token}` : null;
  }

  // 请求拦截：注入 Authorization 与 Accept-Language
  client.addRequestInterceptor({
    fulfilled: async (config) => {
      const accessStore = useAccessStore();
      config.headers = config.headers || {};
      config.headers.Authorization = formatToken(accessStore.accessToken);
      config.headers['Accept-Language'] = preferences.app.locale;
      attachFrontendLocationHeaders(config.headers as Record<string, any>);
      return config;
    },
  });

  // 响应拦截：开发环境记录 X-Trace-Id 到 window，成功和失败响应都可用于联调
  if (import.meta.env.DEV) {
    client.addResponseInterceptor({
      fulfilled: (response) => {
        cacheTraceId(response);
        return response;
      },
      rejected: (error) => {
        cacheTraceId(error?.response);
        return Promise.reject(error);
      },
    });
  }

  // 响应解包：后续业务拦截器拿到的就是 body 数据
  client.addResponseInterceptor(drfBodyInterceptor());

  // 401 处理：单飞 refresh + 队列重发
  client.addResponseInterceptor(
    authenticateResponseInterceptor({
      client,
      doReAuthenticate,
      doRefreshToken,
      enableRefreshToken: preferences.app.enableRefreshToken,
      formatToken,
    }),
  );

  // 通用错误处理：从 DRF 标准错误体提取 detail / non_field_errors / 字段错误
  client.addResponseInterceptor(
    errorMessageResponseInterceptor((msg: string, error) => {
      const notice = resolveRequestErrorNotice(msg, error);
      if (!notice.shouldNotify || !notice.displayMessage) return;
      scheduleApiErrorNotice(notice.target, () => {
        const payload = {
          content: notice.displayMessage,
          key: `api-${notice.level}-${notice.displayMessage}`,
        };
        if (notice.level === 'warning') {
          message.warning(payload);
          return;
        }
        message.error(payload);
      });
    }),
  );

  return client;
}

// 主请求客户端：默认返回 body（drfBodyInterceptor 处理）
export const requestClient = createRequestClient(apiURL, {
  responseReturn: 'body',
});

// 基础客户端：用于 refresh / logout 等不需要 401 重试的场景，同样解包 body
function createBaseClient(baseURL: string) {
  const client = new RequestClient({
    baseURL,
    responseReturn: 'body',
    timeout: API_BASE_REQUEST_TIMEOUT,
  });
  client.addResponseInterceptor(drfBodyInterceptor());
  return client;
}

export const baseRequestClient = createBaseClient(apiURL);
