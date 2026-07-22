<script setup lang="ts">
import type { BacktestKlineSnapshot, KlineCoverage } from '#/api';

import { Card } from 'ant-design-vue';

import KlineChart from '../../market/kline/kline-chart.vue';

defineProps<{
  coverage: KlineCoverage;
  exchange: string;
  isDark: boolean;
  name: string;
  snapshot: BacktestKlineSnapshot;
  symbol: string;
}>();
</script>

<template>
  <Card class="backtest-kline-panel" :bordered="false">
    <div class="mb-4">
      <h2 class="m-0 text-lg font-semibold text-foreground">
        {{ name || symbol }} · {{ symbol }}.{{ exchange }} K 线
      </h2>
      <p class="mb-0 mt-1 text-xs text-muted-foreground">
        {{ coverage.actual_start_date }} 至 {{ coverage.actual_end_date }} ·
        日线 · {{ snapshot.bars.length }} 根
      </p>
    </div>
    <KlineChart :bars="snapshot.bars" :is-dark="isDark" />
    <div class="mt-3 text-xs text-muted-foreground">
      行情准备完成后加载最近五年日线；图表只能在真实 K
      线首末时间内缩放与拖动，不能选择数据为空的日期。
    </div>
  </Card>
</template>

<style scoped>
.backtest-kline-panel {
  color: hsl(var(--foreground));
  background: hsl(var(--card));
  border: 1px solid hsl(var(--border));
  box-shadow: 0 8px 30px hsl(var(--foreground) / 4%);
}

:global(.dark) .backtest-kline-panel {
  box-shadow: 0 12px 36px rgb(0 0 0 / 24%);
}
</style>
