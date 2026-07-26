import { readFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

import { describe, expect, it } from 'vitest';

const currentDir = dirname(fileURLToPath(import.meta.url));

function readSource(relativePath: string) {
  return readFileSync(resolve(currentDir, relativePath), 'utf8');
}

describe('公开回测快照分享契约', () => {
  it('静态注册带令牌的免登录路由并读取公开快照', () => {
    const coreRoutes = readSource('../../../router/routes/core.ts');
    const guard = readSource('../../../router/guard.ts');
    const page = readSource('index.vue');
    const publicApi = readSource('../../../api/backtest-share.ts');

    expect(coreRoutes).toContain("name: 'PublicBacktestShare'");
    expect(coreRoutes).toContain("path: '/backtest/share/:token'");
    expect(coreRoutes).toContain('ignoreAccess: true');
    expect(coreRoutes).toContain('hideInMenu: true');
    expect(coreRoutes).toContain('hideInTab: true');
    expect(guard).toContain('coreRouteNames.includes');
    expect(publicApi).toContain('baseRequestClient.get<PublicBacktestShare>');
    expect(publicApi).toContain('/public/backtest-shares/');
    expect(page).toContain('无需登录');
    expect(page).toContain('策略表现');
    expect(page).toContain('资金周转值');
    expect(page).toContain('资金收益率');
    expect(page).toContain('总收益金额÷资金周转值');
    expect(page).toContain('loadedShare.schema_version !== 2');
    expect(page).toContain('该分享使用旧版资金指标，请联系分享者重新生成。');
    expect(page).not.toContain('利用资金收益率');
    expect(page).toContain('<EquityChart');
    expect(page).toContain('成交明细');
    expect(page).toContain('share.result.trades');
    expect(page).toContain(':is-dark="isDark"');
  });

  it('四种策略使用各自唯一的分享创建接口', () => {
    const gridApi = readSource('../../../api/grid-backtest.ts');
    const dipApi = readSource('../../../api/dip-buy-backtest.ts');
    const positionApi = readSource('../../../api/position-loss-backtest.ts');
    const drawdownApi = readSource('../../../api/drawdown-buy-backtest.ts');
    const gridPage = readSource('../grid/index.vue');
    const dipPage = readSource('../dip-buy/index.vue');
    const positionPage = readSource('../position-loss/index.vue');
    const drawdownPage = readSource('../drawdown-buy/index.vue');

    expect(gridApi).toContain("'/grid-backtests/shares/'");
    expect(gridApi).not.toContain("'/dip-buy-backtests/shares/'");
    expect(dipApi).toContain("'/dip-buy-backtests/shares/'");
    expect(dipApi).not.toContain("'/grid-backtests/shares/'");
    expect(positionApi).toContain("'/position-loss-backtests/shares/'");
    expect(positionApi).not.toContain("'/dip-buy-backtests/shares/'");
    expect(drawdownApi).toContain("'/drawdown-buy-backtests/shares/'");
    expect(drawdownApi).not.toContain("'/dip-buy-backtests/shares/'");
    expect(drawdownApi).not.toContain("'/position-loss-backtests/shares/'");
    expect(gridPage).toContain('createGridBacktestShareApi');
    expect(gridPage).toContain('lastRunPayload');
    expect(dipPage).toContain('createDipBuyBacktestShareApi');
    expect(dipPage).toContain('createPositionLossBacktestShareApi');
    expect(positionPage).toContain('strategy-type="position_loss"');
    expect(drawdownPage).toContain('strategy-type="drawdown"');
  });

  it('页头展示可直接访问的 GitHub 项目地址', () => {
    const page = readSource('index.vue');

    expect(page).toContain(
      "const PROJECT_REPOSITORY_URL = 'https://github.com/uasier/Backtest';",
    );
    expect(page).toContain(':href="PROJECT_REPOSITORY_URL"');
    expect(page).toContain('github.com/uasier/Backtest');
    expect(page).toContain('target="_blank"');
    expect(page).toContain('rel="noopener noreferrer"');
    expect(page).toContain('在 GitHub 查看 Backtest 项目（在新窗口打开）');
    expect(page).toContain('focus-visible:ring-ring');
    expect(page).toContain('sm:w-auto');
    expect(page).toContain('<Github');
    expect(page).toContain('<ExternalLink');
    expect(page.indexOf(':href="PROJECT_REPOSITORY_URL"')).toBeLessThan(
      page.indexOf('v-if="loading"'),
    );
  });

  it('分享页由全站统计统一记录且不发送令牌', () => {
    const page = readSource('index.vue');
    const analytics = readSource('../../../router/page-analytics.ts');
    const router = readSource('../../../router/index.ts');

    expect(page).not.toContain('trackPublicBacktestShareVisit');
    expect(router).toContain(
      "import { setupPageAnalytics } from './page-analytics';",
    );
    expect(router).toContain('setupPageAnalytics(router);');
    expect(analytics).toContain("PublicBacktestShare: '/backtest/share'");
    expect(analytics).toContain("FallbackNotFound: '/404'");
    expect(analytics).toContain(
      "const ANALYTICS_CONFIG_PATH = '/analytics/site-config.json';",
    );
    expect(analytics).toContain(
      "const ANALYTICS_SCRIPT_PATH = '/analytics/script.js';",
    );
    expect(analytics).toContain("script.dataset.autoTrack = 'false';");
    expect(analytics).not.toContain('route.params');
  });

  it('分享按钮使用服务端令牌生成链接并保留复制回退', () => {
    const button = readSource('backtest-share-button.vue');

    expect(button).toContain("name: 'PublicBacktestShare'");
    expect(button).toContain('params: { token: created.token }');
    expect(button).toContain('navigator.clipboard');
    expect(button).toContain('手动复制链接');
    expect(button).toContain('收益指标、权益曲线和成交明细');
    expect(button).toContain('不包含账户信息');
  });

  it('分享页读取具备代次守卫，且公开路由不额外探测账号初始化状态', () => {
    const page = readSource('index.vue');
    const guard = readSource('../../../router/guard.ts');

    // 快速切换分享链接时，慢返的旧响应不得覆盖新 token 的结果。
    expect(page).toContain('let loadSequence = 0');
    expect(page).toContain('const sequence = ++loadSequence');
    expect(page).toContain('if (sequence !== loadSequence) return');
    // 匿名访客打开公开分享页不应被额外的阻塞式状态请求拖慢。
    expect(guard).toContain('!to.meta.ignoreAccess');
    expect(guard).toContain('accountSetupComplete');
  });
});
