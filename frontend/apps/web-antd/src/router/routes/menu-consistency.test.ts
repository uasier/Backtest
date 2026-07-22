import type { RouteRecordRaw } from 'vue-router';

import { readFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

import { describe, expect, it } from 'vitest';

import backtestRoutes from './modules/backtest';
import marketRoutes from './modules/market';
import systemRoutes from './modules/system';
import tradingFeeRoutes from './modules/trading-fees';

type PermissionCode = string | string[];

interface RouteEntry {
  alias?: string[];
  name: string;
  path: string;
  permissionCode: null | PermissionCode;
}

interface ManifestRoute {
  alias?: string[];
  children?: ManifestRoute[];
  meta?: {
    permissionCode?: PermissionCode;
  };
  name: string;
  path: string;
}

const currentDir = dirname(fileURLToPath(import.meta.url));
const manifestPath = resolve(
  currentDir,
  '../../../../../../backend/apps/metadata/menu_routes.json',
);

function joinRoutePath(parentPath: string, path: string): string {
  if (path.startsWith('/')) return path;
  const prefix = parentPath === '/' ? '' : parentPath.replace(/\/$/, '');
  return `${prefix}/${path}`.replaceAll(/\/+/g, '/');
}

function collectFrontendRoutes(
  routes: RouteRecordRaw[],
  parentPath = '',
  entries = new Map<string, RouteEntry>(),
) {
  for (const route of routes) {
    const routeName = String(route.name || '');
    const routePath = joinRoutePath(parentPath, route.path);
    if (routeName) {
      let alias: string[] | undefined;
      if (Array.isArray(route.alias)) {
        alias = route.alias;
      } else if (route.alias) {
        alias = [route.alias];
      }
      entries.set(routeName, {
        alias,
        name: routeName,
        path: routePath,
        permissionCode:
          (route.meta?.permissionCode as PermissionCode | undefined) ?? null,
      });
    }
    if (route.children)
      collectFrontendRoutes(route.children, routePath, entries);
  }
  return entries;
}

function collectManifestRoutes(
  routes: ManifestRoute[],
  entries: RouteEntry[] = [],
) {
  for (const route of routes) {
    entries.push({
      alias: route.alias,
      name: route.name,
      path: route.path,
      permissionCode: route.meta?.permissionCode ?? null,
    });
    if (route.children) collectManifestRoutes(route.children, entries);
  }
  return entries;
}

describe('router/menu consistency', () => {
  it('后端菜单清单与业务及系统前端路由保持一致', () => {
    const manifest = JSON.parse(
      readFileSync(manifestPath, 'utf8'),
    ) as ManifestRoute[];
    const frontendRoutes = collectFrontendRoutes([
      ...backtestRoutes,
      ...marketRoutes,
      ...systemRoutes,
      ...tradingFeeRoutes,
    ]);
    const manifestRoutes = collectManifestRoutes(manifest);

    expect(new Set(manifestRoutes.map((route) => route.name)).size).toBe(
      manifestRoutes.length,
    );

    for (const route of manifestRoutes) {
      const frontendRoute = frontendRoutes.get(route.name);
      expect(frontendRoute).toBeDefined();
      expect(frontendRoute?.path).toBe(route.path);
      expect(frontendRoute?.alias).toEqual(route.alias);
      expect(frontendRoute?.permissionCode).toEqual(route.permissionCode);
    }
  });
});
