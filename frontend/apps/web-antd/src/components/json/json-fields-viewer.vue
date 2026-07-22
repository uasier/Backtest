<script setup lang="ts">
import { computed, ref } from 'vue';

import { Button, Empty } from 'ant-design-vue';

/**
 * JSON 字段折叠查看器
 * - 用于展示 fields / current_nodes / role_owners 等结构化原始数据
 * - 默认折叠，点击展开后渲染缩进 JSON
 * - 不依赖第三方组件，避免引入 vue-json-viewer 体积
 */
defineOptions({ name: 'JsonFieldsViewer' });

const props = withDefaults(
  defineProps<{
    data: unknown;
    /** 默认是否展开 */
    defaultExpanded?: boolean;
    /** 标题（折叠头展示） */
    label?: string;
  }>(),
  {
    defaultExpanded: false,
    label: '原始字段',
  },
);

const expanded = ref(props.defaultExpanded);

const isEmpty = computed(() => {
  const v = props.data;
  if (v === null || v === undefined) return true;
  if (Array.isArray(v) && v.length === 0) return true;
  if (typeof v === 'object' && Object.keys(v as object).length === 0)
    return true;
  return false;
});

const formatted = computed(() => {
  try {
    return JSON.stringify(props.data, null, 2);
  } catch {
    return String(props.data);
  }
});
</script>

<template>
  <div class="border-border rounded border">
    <div class="bg-muted/40 flex items-center justify-between px-3 py-2">
      <span class="text-sm font-medium">{{ label }}</span>
      <Button
        v-if="!isEmpty"
        type="link"
        size="small"
        @click="expanded = !expanded"
      >
        {{ expanded ? '收起' : '展开' }}
      </Button>
    </div>
    <Empty
      v-if="isEmpty"
      description="无数据"
      class="my-3"
      :image-style="{ height: '40px' }"
    />
    <div v-else-if="expanded" class="overflow-auto p-3 text-xs leading-relaxed">
      <code class="whitespace-pre">{{ formatted }}</code>
    </div>
  </div>
</template>
