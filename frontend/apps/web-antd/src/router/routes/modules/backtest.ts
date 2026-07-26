import type { RouteRecordRaw } from 'vue-router';

const routes: RouteRecordRaw[] = [
  {
    component: () => import('#/views/backtest/grid/index.vue'),
    meta: {
      icon: 'lucide:grid-3x3',
      order: 2,
      permissionCode: 'backtest:grid:view',
      title: '网格回测',
    },
    name: 'GridBacktest',
    path: '/backtest/grid',
  },
  {
    component: () => import('#/views/backtest/dip-buy/index.vue'),
    meta: {
      icon: 'lucide:chart-no-axes-combined',
      order: 3,
      permissionCode: 'backtest:dip-buy:view',
      title: '跌幅加仓',
    },
    name: 'DipBuyBacktest',
    path: '/backtest/dip-buy',
  },
  {
    component: () => import('#/views/backtest/position-loss/index.vue'),
    meta: {
      icon: 'lucide:chart-spline',
      order: 4,
      permissionCode: 'backtest:position-loss:view',
      title: '持仓亏损加仓',
    },
    name: 'PositionLossBacktest',
    path: '/backtest/position-loss',
  },
  {
    component: () => import('#/views/backtest/drawdown-buy/index.vue'),
    meta: {
      icon: 'lucide:chart-candlestick',
      order: 5,
      permissionCode: 'backtest:drawdown-buy:view',
      title: '回撤买入',
    },
    name: 'DrawdownBuyBacktest',
    path: '/backtest/drawdown-buy',
  },
  {
    component: () => import('#/views/backtest/drawdown-analysis/index.vue'),
    meta: {
      icon: 'lucide:chart-no-axes-column-increasing',
      order: 6,
      permissionCode: 'backtest:drawdown-analysis:view',
      title: '回撤收益分析',
    },
    name: 'DrawdownAnalysis',
    path: '/backtest/drawdown-analysis',
  },
];

export default routes;
