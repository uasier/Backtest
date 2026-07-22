<script lang="ts" setup>
import { computed, ref } from 'vue';

import { Popover } from 'ant-design-vue';

declare const __APP_ENV__: string | undefined;
declare const __APP_GIT_LOG__: string | undefined;

const TEST_ENV_ALIASES = new Set([
  'stage',
  'staging',
  'test',
  'testing',
  'uat',
]);

const open = ref(false);

const buildAppEnv = typeof __APP_ENV__ === 'string' ? __APP_ENV__ : '';
const buildGitLog = typeof __APP_GIT_LOG__ === 'string' ? __APP_GIT_LOG__ : '';

function normalizeEnv(value?: string) {
  return (value ?? '').trim().toLowerCase();
}

const isTestEnvironment = computed(() => {
  const explicitEnv = normalizeEnv(import.meta.env.VITE_APP_ENV || buildAppEnv);
  if (explicitEnv) {
    return TEST_ENV_ALIASES.has(explicitEnv);
  }
  return TEST_ENV_ALIASES.has(normalizeEnv(import.meta.env.MODE));
});

const gitLogText = computed(() => {
  return buildGitLog.trim() || '当前构建未注入 git log。';
});
</script>

<template>
  <Popover
    v-if="isTestEnvironment"
    v-model:open="open"
    overlay-class-name="test-environment-popover"
    placement="bottomRight"
    trigger="click"
  >
    <template #title>
      <div class="test-environment-popover__title">测试环境 Git Log</div>
    </template>
    <template #content>
      <pre class="test-environment-popover__log">{{ gitLogText }}</pre>
    </template>
    <button
      :aria-expanded="open"
      aria-label="测试环境，点击查看 git log"
      class="test-environment-badge"
      type="button"
    >
      <span class="test-environment-badge__dot" aria-hidden="true"></span>
      <span>测试环境</span>
    </button>
  </Popover>
</template>

<style scoped>
.test-environment-badge {
  display: inline-flex;
  gap: 6px;
  align-items: center;
  height: 28px;
  padding: 0 10px;
  margin-right: 8px;
  font-size: 12px;
  font-weight: 700;
  line-height: 1;
  color: var(--ant-color-warning-text, #ad4e00);
  cursor: pointer;
  background: linear-gradient(
    135deg,
    color-mix(in srgb, var(--ant-color-warning-bg, #fff7e6) 88%, white),
    color-mix(in srgb, var(--ant-color-warning-bg, #fff7e6) 72%, #fff1b8)
  );
  border: 1px solid var(--ant-color-warning-border, #ffd591);
  border-radius: 999px;
  box-shadow: 0 8px 18px rgb(250 140 22 / 12%);
  transition:
    transform 0.18s ease,
    box-shadow 0.18s ease,
    border-color 0.18s ease;
}

.test-environment-badge:hover,
.test-environment-badge:focus-visible {
  outline: none;
  border-color: var(--ant-color-warning, #faad14);
  box-shadow: 0 10px 24px rgb(250 140 22 / 20%);
  transform: translateY(-1px);
}

.test-environment-badge__dot {
  width: 7px;
  height: 7px;
  background: var(--ant-color-warning, #faad14);
  border-radius: 999px;
  box-shadow: 0 0 0 4px rgb(250 173 20 / 18%);
}

.test-environment-popover__title {
  font-size: 13px;
  font-weight: 700;
  color: var(--ant-color-text, rgb(0 0 0 / 88%));
}

.test-environment-popover__log {
  width: min(560px, calc(100vw - 48px));
  max-height: 340px;
  padding: 12px;
  margin: 0;
  overflow: auto;
  font-family: SFMono-Regular, Consolas, 'Liberation Mono', Menlo, monospace;
  font-size: 12px;
  line-height: 1.55;
  color: var(--ant-color-text, rgb(0 0 0 / 88%));
  white-space: pre-wrap;
  background: var(--ant-color-fill-quaternary, rgb(0 0 0 / 2%));
  border: 1px solid var(--ant-color-border-secondary, #f0f0f0);
  border-radius: 10px;
}

:global(.test-environment-popover .ant-popover-inner) {
  border: 1px solid
    color-mix(in srgb, var(--ant-color-warning, #faad14) 24%, transparent);
  box-shadow: 0 14px 34px rgb(15 23 42 / 16%);
}
</style>
