import { readFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

import { describe, expect, it } from 'vitest';

const currentDir = dirname(fileURLToPath(import.meta.url));

function readSource(relativePath: string) {
  return readFileSync(resolve(currentDir, relativePath), 'utf8');
}

describe('用户字段契约', () => {
  it('用户 API、个人资料和管理页面不再暴露 ADB 端口', () => {
    const sources = [
      readSource('../../api/core/auth.ts'),
      readSource('../../api/system-users.ts'),
      readSource('profile.vue'),
      readSource('../system/users/index.vue'),
    ].join('\n');

    expect(sources).not.toMatch(/adb_port|ADB\s*端口|ADB\s*调试端口/i);
  });
});
