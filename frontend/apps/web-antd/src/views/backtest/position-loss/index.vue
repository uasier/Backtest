<script setup lang="ts">
import DownAddBacktestPage from '../dip-buy/index.vue';

defineOptions({ name: 'PositionLossBacktest' });
</script>

<template>
  <DownAddBacktestPage strategy-type="position_loss" />
</template>
