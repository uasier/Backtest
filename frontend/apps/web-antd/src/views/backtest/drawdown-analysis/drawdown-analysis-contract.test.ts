import { readFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

import { describe, expect, it } from 'vitest';

const currentDir = dirname(fileURLToPath(import.meta.url));

function readSource(relativePath: string) {
  return readFileSync(resolve(currentDir, relativePath), 'utf8');
}

describe('回撤收益分析页面契约', () => {
  it('使用独立接口、权限、菜单和全站统计路由', () => {
    const api = readSource('../../../api/drawdown-analysis.ts');
    const menu = readSource(
      '../../../../../../../backend/apps/metadata/menu_routes.json',
    );
    const page = readSource('index.vue');
    const charts = readSource('drawdown-analysis-charts.vue');
    const tableSorters = readSource('drawdown-analysis-table-sorters.ts');
    const permissions = readSource(
      '../../../../../../../backend/apps/permissions/builtin_permission_data/drawdown_analysis.py',
    );
    const routes = readSource('../../../router/routes/modules/backtest.ts');

    expect(api).toContain('/drawdown-analyses/coverage/');
    expect(api).toContain('/drawdown-analyses/market-data/prepare/');
    expect(api).toContain('/drawdown-analyses/market-data/status/');
    expect(api).toContain('/drawdown-analyses/run/');
    expect(api).not.toContain('/drawdown-buy-backtests/');
    expect(routes).toContain("name: 'DrawdownAnalysis'");
    expect(routes).toContain("path: '/backtest/drawdown-analysis'");
    expect(routes).toContain(
      "permissionCode: 'backtest:drawdown-analysis:view'",
    );
    expect(menu).toContain('"name": "DrawdownAnalysis"');
    expect(menu).toContain('"component": "backtest/drawdown-analysis/index"');
    expect(permissions).toContain('backtest:drawdown-analysis:view');
    expect(permissions).toContain('backtest:drawdown-analysis:run');
    expect(page).toContain("defineOptions({ name: 'DrawdownAnalysis' })");
    expect(page).toContain('回撤买点阈值（%）');
    expect(page).toContain('目标收益率（%）');
    expect(page).toContain('每个达到阈值的日期独立作为候选买点');
    expect(page).toContain('回撤买点与目标收益周期');
    expect(page).toContain('每日回撤数据');
    expect(page).toContain('max_drawdown_to_date');
    expect(page).toContain('trading_days_to_target');
    expect(page).toContain('<DrawdownAnalysisCharts');
    expect(page).toContain(':drawdown-threshold="result.drawdown_threshold"');
    expect(page).toContain(':target-return="result.target_return"');
    expect(charts).toContain('逐日回撤趋势与候选买点');
    expect(charts).toContain('目标收益达标交易日');
    expect(charts).toContain('createPriceLine');
    expect(charts).toContain('createSeriesMarkers');
    expect(charts).toContain('HistogramSeries');
    expect(page.match(/sorter:/g)).toHaveLength(9);
    expect(page).toContain('compareNullableNumber');
    expect(page).toContain('compareBoolean');
    expect(tableSorters).toContain("sortOrder === 'descend'");
  });

  it('复用行情组件并覆盖亮色和暗色主题', () => {
    const page = readSource('index.vue');
    const charts = readSource('drawdown-analysis-charts.vue');

    expect(page).toContain('<MarketDataStatus');
    expect(page).toContain('<BacktestKlineCard');
    expect(page).toContain(':is-dark="isDark"');
    expect(page).toContain('hsl(var(--foreground))');
    expect(page).toContain('hsl(var(--card))');
    expect(page).toContain('hsl(var(--border))');
    expect(page).toContain(':global(.dark) .analysis-panel');
    expect(charts).toContain('props.isDark');
    expect(charts).toContain('hsl(var(--card))');
    expect(charts).toContain('hsl(var(--border))');
    expect(charts).toContain(':global(.dark) .chart-tooltip');
    // 四步操作指引：步骤条、运行按钮禁用原因与空态引导。
    expect(page).toContain('<Steps');
    expect(page).toContain(':current="currentStep"');
    expect(page).toContain('第 2 步 · 分析参数设置');
    expect(page).toContain('第 3 步 · 开始分析');
    expect(page).toContain('runDisabledReason');
    expect(page).toContain('按顶部步骤操作');
  });
});
