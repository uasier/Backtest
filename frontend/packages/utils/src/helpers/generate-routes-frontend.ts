import type { RouteRecordRaw } from 'vue-router';

import { mapTree } from '@vben-core/shared/utils';

/**
 * 动态生成路由 - 前端方式
 */
async function generateRoutesByFrontend(
  routes: RouteRecordRaw[],
  roles: string[],
  forbiddenComponent?: RouteRecordRaw['component'],
  accessCodes: string[] = [],
): Promise<RouteRecordRaw[]> {
  // 优先按 RBAC 权限码过滤路由；父级作为容器时，只要任一子页面可访问就保留。
  const finalRoutes = filterRoutesByAccess(routes, roles, accessCodes);

  if (!forbiddenComponent) {
    return finalRoutes;
  }

  // 如果有禁止访问的页面，将禁止访问的页面替换为403页面
  return mapTree(finalRoutes, (route) => {
    if (menuHasVisibleWithForbidden(route)) {
      route.component = forbiddenComponent;
    }
    return route;
  });
}

/**
 * 判断路由是否有权限访问
 * @param route
 * @param access
 */
function hasAuthority(route: RouteRecordRaw, access: string[]) {
  const authority = route.meta?.authority;
  if (!authority) {
    return true;
  }
  const canAccess = access.some((value) => authority.includes(value));

  return canAccess || (!canAccess && menuHasVisibleWithForbidden(route));
}

function hasPermissionCode(route: RouteRecordRaw, accessCodes: string[]) {
  const permissionCode = route.meta?.permissionCode;
  if (!permissionCode) {
    return true;
  }
  const requiredCodes = Array.isArray(permissionCode)
    ? permissionCode
    : [permissionCode];
  const userCodeSet = new Set(accessCodes);
  const canAccess = requiredCodes.some((code) => userCodeSet.has(code));

  return canAccess || (!canAccess && menuHasVisibleWithForbidden(route));
}

function hasRouteAccess(
  route: RouteRecordRaw,
  roles: string[],
  accessCodes: string[],
) {
  if (route.meta?.permissionCode) {
    return hasPermissionCode(route, accessCodes);
  }
  return hasAuthority(route, roles);
}

function normalizeRoutePath(parentPath: string, path: string) {
  if (!path) return parentPath || '/';
  if (path.startsWith('/')) return path;
  const base = parentPath && parentPath !== '/' ? parentPath : '';
  return `${base}/${path}`.replaceAll(/\/+/g, '/');
}

function firstAccessibleRoutePath(
  route: RouteRecordRaw,
  parentPath: string,
): string {
  const fullPath = normalizeRoutePath(parentPath, route.path || '');
  if (typeof route.redirect === 'string') {
    return route.redirect;
  }
  const firstChild = route.children?.[0];
  if (firstChild) {
    return firstAccessibleRoutePath(firstChild, fullPath);
  }
  return fullPath;
}

function hasRedirectTarget(
  routes: RouteRecordRaw[],
  redirect: string,
  parentPath: string,
): boolean {
  return routes.some((route) => {
    const fullPath = normalizeRoutePath(parentPath, route.path || '');
    if (fullPath === redirect) return true;
    if (typeof route.redirect === 'string' && route.redirect === redirect) {
      return true;
    }
    return route.children?.length
      ? hasRedirectTarget(route.children, redirect, fullPath)
      : false;
  });
}

function filterRoutesByAccess(
  routes: RouteRecordRaw[],
  roles: string[],
  accessCodes: string[],
  parentPath = '',
): RouteRecordRaw[] {
  const result: RouteRecordRaw[] = [];
  for (const route of routes) {
    const fullPath = normalizeRoutePath(parentPath, route.path || '');
    const children = route.children?.length
      ? filterRoutesByAccess(route.children, roles, accessCodes, fullPath)
      : [];

    const hasAccess = hasRouteAccess(route, roles, accessCodes);
    if (!hasAccess && children.length === 0) {
      continue;
    }
    if (!route.component && route.children?.length && children.length === 0) {
      continue;
    }

    const nextRoute: RouteRecordRaw = { ...route };
    if (children.length > 0) {
      nextRoute.children = children;
      if (
        typeof nextRoute.redirect === 'string' &&
        !hasRedirectTarget(children, nextRoute.redirect, fullPath)
      ) {
        const firstChild = children[0];
        if (firstChild) {
          nextRoute.redirect = firstAccessibleRoutePath(firstChild, fullPath);
        }
      }
    } else if (Reflect.has(nextRoute, 'children')) {
      delete nextRoute.children;
    }
    result.push(nextRoute);
  }
  return result;
}

/**
 * 判断路由是否在菜单中显示，但是访问会被重定向到403
 * @param route
 */
function menuHasVisibleWithForbidden(route: RouteRecordRaw) {
  return (
    !!route.meta?.authority &&
    Reflect.has(route.meta || {}, 'menuVisibleWithForbidden') &&
    !!route.meta?.menuVisibleWithForbidden
  );
}

export { generateRoutesByFrontend, hasAuthority, hasPermissionCode };
