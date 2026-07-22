import { nextTick } from 'vue';

import { useAccessStore, useUserStore } from '@vben/stores';

import { afterEach, describe, expect, it } from 'vitest';

import AccessControl from './access-control.vue';

async function mountAccessControlFixture(props: Record<string, unknown>) {
  const { createApp, h } = await import('vue');
  const { initStores } = await import('@vben/stores');

  const host = document.createElement('div');
  document.body.append(host);

  const app = createApp({
    render: () =>
      h(AccessControl, props, {
        default: () => '允许访问',
      }),
  });
  await initStores(app, {
    namespace: `access-control-${crypto.randomUUID()}`,
  });
  app.mount(host);

  return { app, host };
}

function hasVisibleContent(host: HTMLElement) {
  return host.textContent?.includes('允许访问') ?? false;
}

describe('accessControl', () => {
  const mountedFixtures: Awaited<
    ReturnType<typeof mountAccessControlFixture>
  >[] = [];

  afterEach(() => {
    for (const fixture of mountedFixtures.splice(0)) {
      fixture.app.unmount();
      fixture.host.remove();
    }
  });

  it('未传 codes 时默认渲染插槽', async () => {
    const fixture = await mountAccessControlFixture({});
    mountedFixtures.push(fixture);

    await nextTick();
    expect(hasVisibleContent(fixture.host)).toBe(true);
  });

  it('mode=all 时要求权限码全部命中', async () => {
    const fixture = await mountAccessControlFixture({
      codes: ['code:a', 'code:b'],
      mode: 'all',
      type: 'code',
    });
    mountedFixtures.push(fixture);

    const accessStore = useAccessStore();
    accessStore.setAccessCodes(['code:a']);
    await nextTick();
    expect(hasVisibleContent(fixture.host)).toBe(false);

    accessStore.setAccessCodes(['code:a', 'code:b']);
    await nextTick();
    expect(hasVisibleContent(fixture.host)).toBe(true);
  });

  it('角色模式下 mode=any 只需命中一个角色', async () => {
    const fixture = await mountAccessControlFixture({
      codes: ['admin', 'manager'],
      mode: 'any',
      type: 'role',
    });
    mountedFixtures.push(fixture);

    const userStore = useUserStore();
    userStore.setUserRoles(['staff']);
    await nextTick();
    expect(hasVisibleContent(fixture.host)).toBe(false);

    userStore.setUserRoles(['manager']);
    await nextTick();
    expect(hasVisibleContent(fixture.host)).toBe(true);
  });

  it('validator 可覆盖默认权限判断', async () => {
    const fixture = await mountAccessControlFixture({
      codes: ['code:a'],
      mode: 'any',
      type: 'code',
      validator: ({ baseResult }: { baseResult: boolean }) => !baseResult,
    });
    mountedFixtures.push(fixture);

    const accessStore = useAccessStore();
    accessStore.setAccessCodes(['code:a']);
    await nextTick();
    expect(hasVisibleContent(fixture.host)).toBe(false);
  });
});
