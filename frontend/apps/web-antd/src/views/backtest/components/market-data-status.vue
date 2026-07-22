<script setup lang="ts">
import type { MarketDataExtraction } from '#/api';

import { computed } from 'vue';

import { Alert, Progress } from 'ant-design-vue';

const props = defineProps<{
  extraction: MarketDataExtraction;
}>();

const active = computed(
  () =>
    props.extraction.status === 'queued' ||
    props.extraction.status === 'running',
);
const alertType = computed<'error' | 'info' | 'success' | 'warning'>(() => {
  if (props.extraction.status === 'succeeded') return 'success';
  if (props.extraction.status === 'failed')
    return props.extraction.available_coverage ? 'warning' : 'error';
  return 'info';
});
const title = computed(() => {
  if (props.extraction.status === 'succeeded') return '行情已准备完成';
  if (props.extraction.status === 'failed')
    return props.extraction.available_coverage
      ? '增量更新失败，已加载原有数据'
      : '行情加载失败';
  return props.extraction.status === 'running'
    ? '正在加载行情数据'
    : '行情任务正在排队';
});
</script>

<template>
  <Alert show-icon :type="alertType" :message="title">
    <template #description>
      <div class="flex flex-col gap-2">
        <span>
          {{ extraction.error || extraction.message || '正在等待任务状态' }}
        </span>
        <Progress
          v-if="active"
          :percent="extraction.progress_percent"
          size="small"
          status="active"
        />
      </div>
    </template>
  </Alert>
</template>
