<script lang="ts" setup>
import type { TimeThemeMode } from '#/services/time-theme-mode';

import { computed, onMounted, onUnmounted, ref } from 'vue';

import {
  preferences,
  updatePreferences,
  usePreferences,
} from '@vben/preferences';

import { Button, Modal } from 'ant-design-vue';

import {
  dismissTimeThemePrompt,
  getMillisecondsUntilNextTimeThemeSwitch,
  readTimeThemePreference,
  resolveTimeThemeMode,
  shouldPromptTimeThemeSwitch,
  writeTimeThemePreference,
} from '#/services/time-theme-mode';

defineOptions({ name: 'TimeThemeSwitcher' });

const open = ref(false);
const recommendedTheme = ref<TimeThemeMode>(resolveTimeThemeMode());
const { theme } = usePreferences();

let switchTimer: number | undefined;

const recommendedThemeText = computed(() =>
  recommendedTheme.value === 'dark' ? '暗色模式' : '亮色模式',
);

const currentThemeText = computed(() =>
  theme.value === 'dark' ? '暗色模式' : '亮色模式',
);

function clearSwitchTimer() {
  if (switchTimer) {
    window.clearTimeout(switchTimer);
    switchTimer = undefined;
  }
}

function updateThemeMode(mode: TimeThemeMode) {
  if (preferences.theme.mode === mode) {
    return;
  }

  updatePreferences({ theme: { mode } });
}

function applyRecommendedTheme() {
  updateThemeMode(recommendedTheme.value);
}

function evaluateTimeThemeSwitch() {
  const now = new Date();
  recommendedTheme.value = resolveTimeThemeMode(now);

  const preference = readTimeThemePreference();
  if (preference === 'auto') {
    applyRecommendedTheme();
    open.value = false;
    return;
  }

  if (preference === 'never') {
    open.value = false;
    return;
  }

  open.value = shouldPromptTimeThemeSwitch({
    currentTheme: theme.value,
    now,
  });
}

function scheduleNextSwitchCheck() {
  clearSwitchTimer();
  switchTimer = window.setTimeout(() => {
    evaluateTimeThemeSwitch();
    scheduleNextSwitchCheck();
  }, getMillisecondsUntilNextTimeThemeSwitch());
}

function handleConfirmSwitch() {
  applyRecommendedTheme();
  open.value = false;
}

function handleAutoSwitch() {
  writeTimeThemePreference('auto');
  applyRecommendedTheme();
  open.value = false;
  scheduleNextSwitchCheck();
}

function handleSkipSwitch() {
  dismissTimeThemePrompt(new Date(), recommendedTheme.value);
  open.value = false;
}

function handleNeverSwitch() {
  writeTimeThemePreference('never');
  open.value = false;
}

onMounted(() => {
  evaluateTimeThemeSwitch();
  scheduleNextSwitchCheck();
});

onUnmounted(() => {
  clearSwitchTimer();
});
</script>

<template>
  <Modal
    v-model:open="open"
    :closable="false"
    :footer="null"
    :keyboard="false"
    :mask-closable="false"
    :wrap-class-name="
      theme === 'dark'
        ? 'time-theme-switch-modal is-dark'
        : 'time-theme-switch-modal'
    "
    centered
    destroy-on-close
    title="按当前时间切换主题"
    width="460px"
  >
    <div class="time-theme-switch">
      <p class="time-theme-switch__description">
        当前时间建议使用 {{ recommendedThemeText }}，你当前正在使用
        {{ currentThemeText }}。是否现在切换？
      </p>
      <p class="time-theme-switch__hint">
        选择“帮我自动切换”或“从不切换”后，会写入
        Cookie，下次打开系统时直接生效。
      </p>
      <div class="time-theme-switch__actions">
        <Button type="primary" @click="handleConfirmSwitch">确认切换</Button>
        <Button class="time-theme-switch__secondary" @click="handleAutoSwitch">
          帮我自动切换
        </Button>
        <Button class="time-theme-switch__secondary" @click="handleSkipSwitch">
          不切换
        </Button>
        <Button
          class="time-theme-switch__danger"
          danger
          @click="handleNeverSwitch"
        >
          从不切换
        </Button>
      </div>
    </div>
  </Modal>
</template>

<style scoped>
.time-theme-switch {
  display: flex;
  flex-direction: column;
  gap: 12px;
  color: hsl(var(--foreground));
}

.time-theme-switch__description,
.time-theme-switch__hint {
  margin: 0;
  line-height: 1.7;
}

.time-theme-switch__hint {
  font-size: 13px;
  color: hsl(var(--muted-foreground));
}

.time-theme-switch__actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  justify-content: flex-end;
  padding-top: 8px;
}

:global(.time-theme-switch-modal) {
  --time-theme-accent: #4f7cff;
  --time-theme-accent-soft: rgb(79 124 255 / 12%);
  --time-theme-bg: hsl(var(--card));
  --time-theme-border: hsl(var(--border));
  --time-theme-shadow: 0 18px 48px rgb(15 23 42 / 18%);
  --time-theme-text: hsl(var(--foreground));
  --time-theme-text-soft: hsl(var(--foreground) / 82%);
  --time-theme-muted: hsl(var(--muted-foreground));
}

:global(.time-theme-switch-modal.is-dark) {
  --time-theme-accent: #7da0ff;
  --time-theme-accent-soft: rgb(125 160 255 / 16%);
  --time-theme-bg: hsl(var(--card));
  --time-theme-border: rgb(148 163 184 / 22%);
  --time-theme-shadow:
    0 1px 0 rgb(255 255 255 / 5%) inset, 0 24px 64px rgb(0 0 0 / 46%);
  --time-theme-text: hsl(var(--foreground));
  --time-theme-text-soft: hsl(var(--foreground) / 86%);
  --time-theme-muted: hsl(var(--muted-foreground));

  color-scheme: dark;
}

:global(.time-theme-switch-modal .ant-modal-content),
:global(.time-theme-switch-modal .ant-modal-header),
:global(.time-theme-switch-modal .ant-modal-body) {
  color: var(--time-theme-text) !important;
  background: var(--time-theme-bg) !important;
}

:global(.time-theme-switch-modal .ant-modal-content) {
  overflow: hidden;
  border: 1px solid var(--time-theme-border) !important;
  box-shadow: var(--time-theme-shadow) !important;
}

:global(.time-theme-switch-modal .ant-modal-header) {
  border-bottom: 1px solid var(--time-theme-border) !important;
}

:global(.time-theme-switch-modal .ant-modal-title) {
  font-weight: 700;
  color: var(--time-theme-text) !important;
}

:global(.time-theme-switch-modal .time-theme-switch__description) {
  color: var(--time-theme-text-soft) !important;
}

:global(.time-theme-switch-modal .time-theme-switch__hint) {
  color: var(--time-theme-muted) !important;
}

:global(.time-theme-switch-modal.is-dark .ant-modal-content) {
  background:
    radial-gradient(
      circle at 18% 0%,
      var(--time-theme-accent-soft),
      transparent 32%
    ),
    var(--time-theme-bg) !important;
}

:global(
  .time-theme-switch-modal.is-dark .ant-btn-default.time-theme-switch__secondary
) {
  color: var(--time-theme-text-soft) !important;
  background: hsl(var(--muted) / 60%) !important;
  border-color: var(--time-theme-border) !important;
}

:global(
  .time-theme-switch-modal.is-dark
    .ant-btn-default.time-theme-switch__secondary:hover
) {
  color: var(--time-theme-accent) !important;
  border-color: var(--time-theme-accent) !important;
}

:global(
  .time-theme-switch-modal.is-dark .ant-btn-default.time-theme-switch__danger
) {
  color: #fb7185 !important;
  background: rgb(244 63 94 / 10%) !important;
  border-color: rgb(244 63 94 / 70%) !important;
}

:global(
  .time-theme-switch-modal.is-dark
    .ant-btn-default.time-theme-switch__danger:hover
) {
  color: #fda4af !important;
  background: rgb(244 63 94 / 16%) !important;
  border-color: #fb7185 !important;
}
</style>
