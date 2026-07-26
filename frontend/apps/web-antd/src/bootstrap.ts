import type { App as VueApp } from 'vue';

import { createApp, watchEffect } from 'vue';

import { registerAccessDirective } from '@vben/access';
import { registerLoadingDirective } from '@vben/common-ui/es/loading';
import { preferences } from '@vben/preferences';
import { initStores } from '@vben/stores';
import '@vben/styles';
import '@vben/styles/antd';

import { useTitle } from '@vueuse/core';

import { $t, setupI18n } from '#/locales';

import { initComponentAdapter } from './adapter/component';
import { initSetupVbenForm } from './adapter/form';
import App from './app.vue';
import { router } from './router';

import './styles/filter.css';
import './styles/modal.css';
import './styles/design-system.css';

function runWhenIdle(callback: () => void) {
  const idleCallback = (
    window as unknown as {
      requestIdleCallback?: (
        callback: () => void,
        options?: { timeout?: number },
      ) => number;
    }
  ).requestIdleCallback;
  if (typeof idleCallback === 'function') {
    idleCallback(callback, { timeout: 2000 });
    return;
  }
  window.setTimeout(callback, 0);
}

function installIdlePlugins(app: VueApp<Element>) {
  runWhenIdle(() => {
    void (async () => {
      try {
        const [{ initTippy }, { MotionPlugin }] = await Promise.all([
          import('@vben/common-ui/es/tippy'),
          import('@vben/plugins/motion'),
        ]);
        initTippy(app);
        app.use(MotionPlugin);
      } catch (error) {
        console.warn('[bootstrap] idle plugin load failed', error);
      }
    })();
  });
}

async function bootstrap(namespace: string) {
  // 初始化组件适配器
  await initComponentAdapter();

  // 初始化表单组件
  await initSetupVbenForm();

  // // 设置弹窗的默认配置
  // setDefaultModalProps({
  //   fullscreenButton: false,
  // });
  // // 设置抽屉的默认配置
  // setDefaultDrawerProps({
  //   zIndex: 1020,
  // });

  const app = createApp(App);

  // 注册v-loading指令
  registerLoadingDirective(app, {
    loading: 'loading', // 在这里可以自定义指令名称，也可以明确提供false表示不注册这个指令
    spinning: 'spinning',
  });

  // 国际化 i18n 配置
  await setupI18n(app);

  // 配置 pinia-tore
  await initStores(app, { namespace });

  // 安装权限指令
  registerAccessDirective(app);

  // 配置路由及路由守卫
  app.use(router);

  // 动态更新标题
  watchEffect(() => {
    if (preferences.app.dynamicTitle) {
      const routeTitle = router.currentRoute.value.meta?.title;
      const pageTitle =
        (routeTitle ? `${$t(routeTitle)} - ` : '') + preferences.app.name;
      useTitle(pageTitle);
    }
  });

  app.mount('#app');
  installIdlePlugins(app);
}

export { bootstrap };
