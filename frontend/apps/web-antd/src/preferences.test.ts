import { describe, expect, it } from 'vitest';

import { overridesPreferences } from './preferences';

describe('web-antd preferences', () => {
  it('启用后端 SimpleJWT refresh token 续期', () => {
    expect(overridesPreferences.app?.enableRefreshToken).toBe(true);
  });
});
