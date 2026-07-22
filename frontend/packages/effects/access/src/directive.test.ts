import { nextTick } from 'vue';

import { updatePreferences } from '@vben/preferences';
import { initStores, useAccessStore, useUserStore } from '@vben/stores';

import { afterEach, beforeEach, describe, expect, it } from 'vitest';

import { registerAccessDirective } from './directive';

async function mountAccessFixture(template: string) {
  const { createApp } = await import('vue');
  const host = document.createElement('div');
  document.body.append(host);
  const app = createApp({ template });
  await initStores(app, { namespace: `v-access-${crypto.randomUUID()}` });
  registerAccessDirective(app);
  app.mount(host);
  return { app, host };
}

describe('v-access', () => {
  const mountedFixtures: Awaited<ReturnType<typeof mountAccessFixture>>[] = [];

  beforeEach(() => {
    updatePreferences({ app: { accessMode: 'backend' } });
  });

  afterEach(() => {
    for (const fixture of mountedFixtures.splice(0)) {
      fixture.app.unmount();
      fixture.host.remove();
    }
  });

  it('权限码刷新后能恢复和隐藏元素', async () => {
    const fixture = await mountAccessFixture(
      '<button v-access:code="[\'system:role:update\']">保存</button>',
    );
    mountedFixtures.push(fixture);

    const accessStore = useAccessStore();
    accessStore.setAccessCodes([]);
    await nextTick();
    expect(fixture.host.querySelector('button')).toBeNull();

    accessStore.setAccessCodes(['system:role:update']);
    await nextTick();
    expect(fixture.host.querySelector('button')?.textContent).toBe('保存');

    accessStore.setAccessCodes([]);
    await nextTick();
    expect(fixture.host.querySelector('button')).toBeNull();
  });

  it('前端角色模式刷新后能恢复和隐藏元素', async () => {
    updatePreferences({ app: { accessMode: 'frontend' } });
    const fixture = await mountAccessFixture(
      '<button v-access:role="\'admin\'">管理</button>',
    );
    mountedFixtures.push(fixture);

    const userStore = useUserStore();
    userStore.setUserRoles([]);
    await nextTick();
    expect(fixture.host.querySelector('button')).toBeNull();

    userStore.setUserRoles(['admin']);
    await nextTick();
    expect(fixture.host.querySelector('button')?.textContent).toBe('管理');

    userStore.setUserRoles([]);
    await nextTick();
    expect(fixture.host.querySelector('button')).toBeNull();
  });
});
