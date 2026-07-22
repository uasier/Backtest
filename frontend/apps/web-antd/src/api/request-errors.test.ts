import { describe, expect, it } from 'vitest';

import {
  isTransientRequestError,
  resolveRequestErrorNotice,
} from './request-errors';

describe('request error notice policy', () => {
  it('uses fallback text for transient network errors', () => {
    const error = new Error('Network Error');

    expect(isTransientRequestError(error)).toBe(true);
    const notice = resolveRequestErrorNotice('网络异常，请稍后重试', error);

    expect(notice.displayMessage).toBe('网络异常，请稍后重试');
    expect(notice.level).toBe('error');
    expect(notice.shouldNotify).toBe(true);
  });

  it('lets page-managed validation errors opt out of global notice', () => {
    const error = {
      config: { errorMessageMode: 'page' },
      response: { data: { name: ['名称不能为空'] } },
    };

    const notice = resolveRequestErrorNotice('请求失败', error);

    expect(notice.displayMessage).toBe('name: 名称不能为空');
    expect(notice.level).toBe('error');
    expect(notice.shouldNotify).toBe(false);
  });

  it('uses re-login copy for invalid migrated login token', () => {
    const error = {
      response: {
        data: {
          code: 'user_identity_changed',
          detail: 'Token user identity mismatch',
        },
        status: 401,
      },
    };

    const notice = resolveRequestErrorNotice('请求失败', error);

    expect(notice.displayMessage).toBe('登录信息已失效，请重新登录');
    expect((error.response.data as { message?: string }).message).toBe(
      '登录信息已失效，请重新登录',
    );
  });
});
