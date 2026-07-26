import type { RouteLocationNormalizedLoaded, RouteRecordRaw } from 'vue-router';

import { describe, expect, it } from 'vitest';

import { resolveAnalyticsPage } from './page-analytics';
import { coreRoutes, fallbackNotFoundRoute } from './routes/core';
import accountRoutes from './routes/modules/account';
import backtestRoutes from './routes/modules/backtest';
import marketRoutes from './routes/modules/market';
import systemRoutes from './routes/modules/system';
import tradingFeeRoutes from './routes/modules/trading-fees';

interface PageRoute {
  meta: RouteRecordRaw['meta'];
  name: string;
  path: string;
}

function joinRoutePath(parentPath: string, path: string) {
  if (path.startsWith('/')) return path;
  const prefix = parentPath === '/' ? '' : parentPath.replace(/\/$/, '');
  return `${prefix}/${path}`.replaceAll(/\/+/g, '/');
}

function collectPageRoutes(
  routes: RouteRecordRaw[],
  parentPath = '',
  pages: PageRoute[] = [],
) {
  for (const route of routes) {
    const path = joinRoutePath(parentPath, route.path);
    if (route.component && !route.redirect) {
      pages.push({
        meta: route.meta,
        name: String(route.name ?? ''),
        path,
      });
    }
    if (route.children) collectPageRoutes(route.children, path, pages);
  }
  return pages;
}

describe('全站统计路由覆盖', () => {
  it('所有可展示页面均产生唯一且不含动态参数的统计路径', () => {
    const pages = collectPageRoutes([
      ...coreRoutes,
      fallbackNotFoundRoute,
      ...accountRoutes,
      ...backtestRoutes,
      ...marketRoutes,
      ...systemRoutes,
      ...tradingFeeRoutes,
    ]);
    const expectedPageNames = [
      'AccountProfile',
      'AccountSecurity',
      'DipBuyBacktest',
      'DrawdownAnalysis',
      'DrawdownBuyBacktest',
      'FallbackNotFound',
      'GridBacktest',
      'KlineMarket',
      'Login',
      'PermissionManage',
      'PositionLossBacktest',
      'PublicBacktestShare',
      'Register',
      'SetupAdmin',
      'TradingFeeSettings',
      'UserManage',
    ];

    expect(pages.map((page) => page.name).toSorted()).toEqual(
      expectedPageNames,
    );
    const analyticsPages = pages.map((page) =>
      resolveAnalyticsPage(page as RouteLocationNormalizedLoaded),
    );
    expect(new Set(analyticsPages.map((page) => page.url)).size).toBe(
      expectedPageNames.length,
    );
    expect(analyticsPages).toContainEqual({
      title: '公开回测快照',
      url: '/backtest/share',
    });
    expect(analyticsPages).toContainEqual({ title: '404', url: '/404' });
    expect(analyticsPages.every((page) => !page.url.includes(':'))).toBe(true);
  });
});
