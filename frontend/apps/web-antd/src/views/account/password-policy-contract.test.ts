import { readFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

import { describe, expect, it } from 'vitest';

const currentDir = dirname(fileURLToPath(import.meta.url));

function readView(relativePath: string) {
  return readFileSync(resolve(currentDir, relativePath), 'utf8');
}

describe('账号密码页面策略契约', () => {
  it('个人改密使用 8 位基础边界并展示后端统一策略错误', () => {
    const source = readView('security.vue');

    expect(source).toContain("{ min: 8, message: '新密码长度至少 8 位' }");
    expect(source).toContain("getErrorMessage(error, '密码修改失败')");
    expect(source).toContain('至少 8 位，拒绝常见或纯数字密码');
    expect(source).not.toMatch(/min:\s*[46],.*新密码/);
  });

  it('管理员新增、编辑和独立重置使用相同的 8 位基础边界', () => {
    const source = readView('../system/users/index.vue');

    expect(source).toContain(
      "? [{ min: 8, message: '填写密码时至少需要 8 位' }]",
    );
    expect(source).toContain(
      ": [{ min: 8, required: true, message: '请输入至少 8 位密码' }]",
    );
    expect(source).toContain(
      ':rules="[{ min: 8, required: true, message: \'请输入至少 8 位密码\' }]"',
    );
    expect(source).toContain('新密码（留空不修改）');
    expect(source).not.toMatch(/min:\s*[46],.*密码/);
  });
});
