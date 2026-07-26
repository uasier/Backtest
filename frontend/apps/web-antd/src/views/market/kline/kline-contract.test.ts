import { readFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

import { describe, expect, it } from 'vitest';

const currentDir = dirname(fileURLToPath(import.meta.url));

function readSource(relativePath: string) {
  return readFileSync(resolve(currentDir, relativePath), 'utf8');
}

describe('k线页面契约', () => {
  it('使用 Canvas 金融图表、亮暗主题、缩放换档和 TradingView 归属', () => {
    const chart = readSource('kline-chart.vue');
    const page = readSource('index.vue');
    const packageJson = readSource('../../../../package.json');
    const workspace = readSource('../../../../../../pnpm-workspace.yaml');

    expect(packageJson).toContain('"lightweight-charts": "catalog:"');
    expect(workspace).toContain('lightweight-charts: 5.2.0');
    expect(chart).toContain('CandlestickSeries');
    expect(chart).toContain('subscribeVisibleLogicalRangeChange');
    expect(chart).toContain('subscribeSizeChange(updateMinimumBarSpacing)');
    expect(chart).toContain('fixLeftEdge: true');
    expect(chart).toContain('fixRightEdge: true');
    expect(chart).toContain('rightOffset: 0');
    expect(chart).toContain('minBarSpacing: klineMinimumBarSpacing');
    expect(chart).toContain('clampTimestampRangeToData');
    expect(chart).toContain('props.isDark');
    expect(page).toContain('selectKlineInterval');
    expect(page).toContain('startKlineExtractionApi');
    expect(page).toContain('pollExtraction');
    expect(page).toContain('提取/增量更新');
    expect(page).toContain('不能选择数据为空的日期');
    expect(page).toContain('单次接口最多返回 2000 根');
    expect(page).toContain('https://www.tradingview.com/');
  });

  it('提取状态轮询具备代次守卫、证券校验与瞬时错误重试', () => {
    const page = readSource('index.vue');

    // 代次守卫：卸载或切换证券后作废在途轮询链，避免后台永续轮询与旧响应覆盖。
    expect(page).toContain('let pollSequence = 0');
    expect(page).toContain('pollSequence += 1');
    expect(page).toContain('if (sequence !== pollSequence) return');
    expect(page).toContain('symbol !== activeSymbol.value');
    // 瞬时网络错误按退避重试，不把进度永久冻结在“提取中”。
    expect(page).toContain('POLL_MAX_RETRIES');
    expect(page).toContain('retries + 1');
    expect(page).toContain('startPolling()');
  });
});
