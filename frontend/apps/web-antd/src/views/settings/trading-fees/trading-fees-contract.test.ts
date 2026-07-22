import { readFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

import { describe, expect, it } from 'vitest';

const currentDir = dirname(fileURLToPath(import.meta.url));

function readSource(relativePath: string) {
  return readFileSync(resolve(currentDir, relativePath), 'utf8');
}

describe('交易费用设置页面契约', () => {
  it('使用专属接口并覆盖四项费用、自动回测提示和亮暗主题', () => {
    const api = readSource('../../../api/trading-fees.ts');
    const page = readSource('index.vue');
    const gridPage = readSource('../../backtest/grid/index.vue');
    const dipBuyPage = readSource('../../backtest/dip-buy/index.vue');

    expect(api).toContain('/trading-fees/me/');
    expect(api).not.toContain('/grid-backtests/');
    expect(api).not.toContain('/dip-buy-backtests/');
    expect(page).toContain('佣金率（%）');
    expect(page).toContain('最低佣金（元/笔）');
    expect(page).toContain('卖出印花税率（%）');
    expect(page).toContain('单边滑点（%）');
    expect(page).toContain('保存并用于后续回测');
    expect(page).toContain('Number.isFinite');
    expect(page).toContain('fee-settings-dark');
    expect(page).toContain('isDark');
    expect(gridPage).toContain('自动带入我的交易费用');
    expect(dipBuyPage).toContain('自动带入我的交易费用');
  });
});
