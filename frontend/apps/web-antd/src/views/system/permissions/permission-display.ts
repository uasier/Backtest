import type { RouteRecordRaw } from 'vue-router';

import type { PermissionItem } from '#/api';

export interface PermissionRouteAncestor {
  name: string;
  order: number;
  orderPath: number[];
  permissionCodes: string[];
  path: string;
  title: string;
}

export interface PermissionRouteInfo {
  ancestors?: PermissionRouteAncestor[];
  breadcrumb: string;
  menuName: string;
  menuPath: string;
  menuPermissionCodes: string[];
  name: string;
  order: number;
  orderPath: number[];
  path: string;
  permissionCodes?: string[];
  title: string;
}

export interface PermissionDisplayRow extends PermissionItem {
  apiDisplay: string;
  key: string;
  moduleLabel: string;
  primaryRoute?: PermissionRouteInfo;
  routeBindings: PermissionRouteInfo[];
  typeColor: string;
  typeLabel: string;
}

const roleColorMap: Record<string, string> = {
  admin: 'blue',
  member: 'default',
  super_admin: 'red',
};

const moduleLabelMap: Record<string, string> = {
  system: '系统',
};

const permissionTypeMap: Record<string, { color: string; label: string }> = {
  api: { color: 'geekblue', label: '接口' },
  button: { color: 'blue', label: '操作' },
  data: { color: 'gold', label: '数据' },
  menu: { color: 'green', label: '页面' },
};

export function roleTagColor(code: string) {
  return roleColorMap[code] || 'purple';
}

interface CollectedRoute {
  activePath: string;
  ancestors: CollectedRoute[];
  hidden: boolean;
  name: string;
  order: number;
  orderPath: number[];
  path: string;
  permissionCodes: string[];
  title: string;
}

function normalizeRoutePath(parentPath: string, path: string) {
  if (!path) return parentPath || '/';
  if (path.startsWith('/')) return path;
  const base = parentPath && parentPath !== '/' ? parentPath : '';
  return `${base}/${path}`.replaceAll(/\/+/g, '/');
}

export function buildRouteCatalog(routes: RouteRecordRaw[]) {
  const byName = new Map<string, PermissionRouteInfo>();
  const byPermissionCode = new Map<string, PermissionRouteInfo[]>();
  const byPath = new Map<string, CollectedRoute>();
  const collectedRoutes: CollectedRoute[] = [];

  function permissionCodesForRoute(route: RouteRecordRaw) {
    const permissionCode = route.meta?.permissionCode;
    if (Array.isArray(permissionCode)) return permissionCode;
    return permissionCode ? [permissionCode] : [];
  }

  function collectRawRoutes(
    routeList: RouteRecordRaw[],
    parentPath = '',
    ancestors: CollectedRoute[] = [],
    parentOrderPath: number[] = [],
  ) {
    routeList.forEach((route, index) => {
      const fullPath = normalizeRoutePath(parentPath, route.path || '');
      const title = route.meta?.title ? String(route.meta.title) : '';
      const order =
        typeof route.meta?.order === 'number' ? route.meta.order : 1000 + index;
      const item: CollectedRoute = {
        activePath: route.meta?.activePath ? String(route.meta.activePath) : '',
        ancestors,
        hidden: Boolean(route.meta?.hideInMenu),
        name: route.name ? String(route.name) : '',
        order,
        orderPath: [...parentOrderPath, order],
        path: fullPath,
        permissionCodes: permissionCodesForRoute(route),
        title,
      };
      collectedRoutes.push(item);
      if (item.path) byPath.set(item.path, item);
      if (route.children?.length) {
        collectRawRoutes(
          route.children,
          fullPath,
          [...ancestors, item],
          [...parentOrderPath, order],
        );
      }
    });
  }

  function routeAncestorInfo(route: CollectedRoute): PermissionRouteAncestor {
    return {
      name: route.name,
      order: route.order,
      orderPath: route.orderPath,
      path: route.path,
      permissionCodes: route.permissionCodes,
      title: route.title,
    };
  }

  function resolveMenuRoute(
    route: CollectedRoute,
    visited = new Set<string>(),
  ): CollectedRoute {
    if (!route.hidden) return route;
    if (route.activePath && !visited.has(route.path)) {
      visited.add(route.path);
      const activeRoute = byPath.get(route.activePath);
      if (activeRoute && activeRoute !== route) {
        return resolveMenuRoute(activeRoute, visited);
      }
    }
    let visibleAncestor: CollectedRoute | undefined;
    for (let index = route.ancestors.length - 1; index >= 0; index -= 1) {
      const ancestor = route.ancestors[index];
      if (ancestor && !ancestor.hidden) {
        visibleAncestor = ancestor;
        break;
      }
    }
    return visibleAncestor || route;
  }

  function visibleMenuAncestors(route: CollectedRoute) {
    return route.ancestors
      .filter((item) => !item.hidden)
      .map((item) => routeAncestorInfo(item));
  }

  function collectRouteCatalog() {
    for (const route of collectedRoutes) {
      const menuRoute = resolveMenuRoute(route);
      const menuAncestors = visibleMenuAncestors(menuRoute);
      const titles = [
        ...menuAncestors.map((item) => item.title).filter(Boolean),
        menuRoute.title,
      ].filter(Boolean);
      const routeInfo: PermissionRouteInfo = {
        ancestors: menuAncestors,
        breadcrumb: titles.join(' / ') || route.path,
        menuName: menuRoute.name,
        menuPath: menuRoute.path,
        menuPermissionCodes: menuRoute.permissionCodes,
        name: route.name,
        order: menuRoute.order,
        orderPath: menuRoute.orderPath,
        path: route.path,
        permissionCodes: route.permissionCodes,
        title: menuRoute.title || route.title,
      };
      if (routeInfo.name) {
        byName.set(routeInfo.name, routeInfo);
      }
      for (const code of route.permissionCodes) {
        const rows = byPermissionCode.get(code) || [];
        rows.push(routeInfo);
        byPermissionCode.set(code, rows);
      }
    }
  }

  collectRawRoutes(routes);
  collectRouteCatalog();
  return { byName, byPermissionCode };
}

function compareOrderPath(left: number[] = [], right: number[] = []) {
  const maxLength = Math.max(left.length, right.length);
  for (let index = 0; index < maxLength; index += 1) {
    const leftOrder = left[index] ?? Number.POSITIVE_INFINITY;
    const rightOrder = right[index] ?? Number.POSITIVE_INFINITY;
    if (leftOrder !== rightOrder) return leftOrder - rightOrder;
  }
  return 0;
}

function uniqueRouteBindings(routes: PermissionRouteInfo[]) {
  const seen = new Set<string>();
  const result: PermissionRouteInfo[] = [];
  for (const route of routes) {
    const key = `${route.name}:${route.path}`;
    if (seen.has(key)) continue;
    seen.add(key);
    result.push(route);
  }
  return result.toSorted((left, right) => {
    const orderCompare = compareOrderPath(left.orderPath, right.orderPath);
    if (orderCompare !== 0) return orderCompare;
    return left.path.localeCompare(right.path);
  });
}

function inferRouteNameByPermissionCode(code: string) {
  if (
    code.startsWith('system:role:') ||
    code.startsWith('system:permission:')
  ) {
    return 'PermissionManage';
  }
  if (code.startsWith('system:user-role:')) {
    return 'PermissionManage';
  }
  if (code.startsWith('system:user:')) return 'UserManage';
  return '';
}

function getPermissionRouteBindings(
  item: PermissionItem,
  routeCatalog: ReturnType<typeof buildRouteCatalog>,
) {
  const routes: PermissionRouteInfo[] = [];
  if (item.route_name) {
    const route = routeCatalog.byName.get(item.route_name);
    if (route) routes.push(route);
  }
  routes.push(...(routeCatalog.byPermissionCode.get(item.code) || []));
  if (routes.length === 0) {
    const routeName = inferRouteNameByPermissionCode(item.code);
    const route = routeName ? routeCatalog.byName.get(routeName) : undefined;
    if (route) routes.push(route);
  }
  return uniqueRouteBindings(routes);
}

function selectPrimaryRouteBinding(
  item: PermissionItem,
  routes: PermissionRouteInfo[],
) {
  if (item.route_name) {
    const explicitRoute = routes.find(
      (route) => route.name === item.route_name,
    );
    if (explicitRoute) return explicitRoute;
  }
  if (item.page_path) {
    const pageRoute = routes.find(
      (route) =>
        route.path === item.page_path || route.menuPath === item.page_path,
    );
    if (pageRoute) return pageRoute;
  }
  return routes[0];
}

function formatPermissionModule(module: string) {
  return moduleLabelMap[module] || module || '其他';
}

function formatApiDisplay(item: PermissionItem) {
  if (!item.api_path) return '—';
  return [item.api_method, item.api_path].filter(Boolean).join(' ');
}

export function toPermissionDisplayRow(
  item: PermissionItem,
  routeCatalog: ReturnType<typeof buildRouteCatalog>,
): PermissionDisplayRow {
  const routeBindings = getPermissionRouteBindings(item, routeCatalog);
  const primaryRoute = selectPrimaryRouteBinding(item, routeBindings);
  const typeMeta = permissionTypeMap[item.permission_type] || {
    color: 'default',
    label: item.permission_type || '其他',
  };
  return {
    ...item,
    apiDisplay: formatApiDisplay(item),
    key: item.code,
    moduleLabel: formatPermissionModule(item.module),
    primaryRoute,
    routeBindings,
    typeColor: typeMeta.color,
    typeLabel: typeMeta.label,
  };
}

export function sortPermissionRows(
  left: PermissionDisplayRow,
  right: PermissionDisplayRow,
) {
  const orderCompare = compareOrderPath(
    left.primaryRoute?.orderPath,
    right.primaryRoute?.orderPath,
  );
  if (orderCompare !== 0) return orderCompare;
  const leftPath = left.primaryRoute?.path || 'zzzz';
  const rightPath = right.primaryRoute?.path || 'zzzz';
  if (leftPath !== rightPath) return leftPath.localeCompare(rightPath);
  if (left.sort_order !== right.sort_order) {
    return left.sort_order - right.sort_order;
  }
  return left.code.localeCompare(right.code);
}

export function countPermissionRoutes(
  codes: string[],
  permissionByCode: Map<string, PermissionDisplayRow>,
) {
  const routes = new Set<string>();
  for (const code of codes) {
    const row = permissionByCode.get(code);
    for (const route of row?.routeBindings || []) {
      routes.add(route.path);
    }
  }
  return routes.size;
}
