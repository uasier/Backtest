import { readFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

import { describe, expect, it } from 'vitest';

const currentDir = dirname(fileURLToPath(import.meta.url));

function readView(name: string) {
  return readFileSync(resolve(currentDir, name), 'utf8');
}

describe('注册与首管理员页面契约', () => {
  it('登录页开放注册入口并说明审批要求', () => {
    const source = readView('login.vue');
    expect(source).toContain(':show-register="true"');
    expect(source).toContain('已通过管理员审批');
  });

  it('普通注册与管理员向导使用各自唯一接口', () => {
    const registerSource = readView('register.vue');
    const setupSource = readView('setup.vue');
    expect(registerSource).toContain('registerApi');
    expect(registerSource).not.toContain('bootstrapAdminApi');
    expect(setupSource).toContain('bootstrapAdminApi');
    expect(setupSource).not.toContain('registerApi');
    expect(registerSource).toContain('管理员批准');
    expect(setupSource).toContain(':show-login="false"');
  });
});
