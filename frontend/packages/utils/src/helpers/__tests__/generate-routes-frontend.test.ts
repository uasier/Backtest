import type { RouteRecordRaw } from 'vue-router';

import { describe, expect, it } from 'vitest';

import {
  generateRoutesByFrontend,
  hasAuthority,
  hasPermissionCode,
} from '../generate-routes-frontend';

// Mock 路由数据
const mockRoutes = [
  {
    meta: {
      authority: ['admin', 'user'],
      hideInMenu: false,
    },
    path: '/reports',
    children: [
      {
        path: '/reports/overview',
        meta: { authority: ['admin'], hideInMenu: false },
      },
      {
        path: '/reports/stats',
        meta: { authority: ['user'], hideInMenu: true },
      },
    ],
  },
  {
    meta: { authority: ['admin'], hideInMenu: false },
    path: '/settings',
  },
  {
    meta: { hideInMenu: false },
    path: '/profile',
  },
] as RouteRecordRaw[];

describe('hasAuthority', () => {
  it('should return true if there is no authority defined', () => {
    expect(hasAuthority(mockRoutes[2], ['admin'])).toBe(true);
  });

  it('should return true if the user has the required authority', () => {
    expect(hasAuthority(mockRoutes[0], ['admin'])).toBe(true);
  });

  it('should return false if the user does not have the required authority', () => {
    expect(hasAuthority(mockRoutes[1], ['user'])).toBe(false);
  });
});

describe('hasPermissionCode', () => {
  it('should return true if there is no permissionCode defined', () => {
    expect(hasPermissionCode(mockRoutes[2], [])).toBe(true);
  });

  it('should return true if the user has one of the required permission codes', () => {
    expect(
      hasPermissionCode(
        {
          meta: {
            permissionCode: ['grid-strategy:read', 'abnormal-request:read'],
          },
          path: '/statistics',
        } as RouteRecordRaw,
        ['abnormal-request:read'],
      ),
    ).toBe(true);
  });

  it('should return false if the user does not have required permission codes', () => {
    expect(
      hasPermissionCode(
        {
          meta: { permissionCode: 'grid-strategy:read' },
          path: '/statistics/grid-strategies',
        } as RouteRecordRaw,
        ['abnormal-request:read'],
      ),
    ).toBe(false);
  });
});

describe('generateRoutesByFrontend', () => {
  it('should handle routes without children', async () => {
    const generatedRoutes = await generateRoutesByFrontend(mockRoutes, [
      'user',
    ]);
    expect(generatedRoutes).toEqual(
      expect.arrayContaining([
        expect.objectContaining({
          path: '/profile', // This route has no children and should be included
        }),
      ]),
    );
  });

  it('should handle empty roles array', async () => {
    const generatedRoutes = await generateRoutesByFrontend(mockRoutes, []);
    expect(generatedRoutes).toEqual(
      expect.arrayContaining([
        // Only routes without authority should be included
        expect.objectContaining({
          path: '/profile',
        }),
      ]),
    );
    expect(generatedRoutes).not.toEqual(
      expect.arrayContaining([
        expect.objectContaining({
          path: '/reports',
        }),
        expect.objectContaining({
          path: '/settings',
        }),
      ]),
    );
  });

  it('should handle missing meta fields', async () => {
    const routesWithMissingMeta = [
      { path: '/path1' }, // No meta
      { meta: {}, path: '/path2' }, // Empty meta
      { meta: { authority: ['admin'] }, path: '/path3' }, // Only authority
    ];
    const generatedRoutes = await generateRoutesByFrontend(
      routesWithMissingMeta as RouteRecordRaw[],
      ['admin'],
    );
    expect(generatedRoutes).toEqual([
      { path: '/path1' },
      { meta: {}, path: '/path2' },
      { meta: { authority: ['admin'] }, path: '/path3' },
    ]);
  });

  it('should prefer RBAC permission codes when route declares permissionCode', async () => {
    const routes = [
      {
        meta: {
          authority: ['super_admin', 'admin'],
          permissionCode: ['grid-strategy:read', 'abnormal-request:read'],
        },
        path: '/statistics',
        children: [
          {
            meta: {
              authority: ['super_admin', 'admin'],
              permissionCode: 'grid-strategy:read',
            },
            path: 'grid-strategies',
          },
          {
            meta: {
              authority: ['super_admin', 'admin'],
              permissionCode: 'abnormal-request:read',
            },
            path: 'abnormal-requests',
          },
        ],
      },
    ] as RouteRecordRaw[];

    const generatedRoutes = await generateRoutesByFrontend(
      routes,
      ['ops_viewer'],
      undefined,
      ['abnormal-request:read'],
    );

    expect(generatedRoutes).toEqual([
      expect.objectContaining({
        children: [
          expect.objectContaining({
            path: 'abnormal-requests',
          }),
        ],
        path: '/statistics',
      }),
    ]);
  });

  it('should keep parent containers when only a child permission code is granted', async () => {
    const routes = [
      {
        meta: { permissionCode: 'resource:read' },
        name: 'Resources',
        path: '/resources',
        redirect: '/resources/catalog',
        children: [
          {
            meta: { permissionCode: 'resource:catalog:read' },
            name: 'Catalog',
            path: 'catalog',
            redirect: '/resources/catalog/list',
            children: [
              {
                meta: { permissionCode: 'resource:catalog:read' },
                name: 'CatalogList',
                path: 'list',
              },
            ],
          },
          {
            meta: { permissionCode: 'resource:record:read' },
            name: 'Records',
            path: 'records',
            redirect: '/resources/records/list',
            children: [
              {
                meta: { permissionCode: 'resource:record:read' },
                name: 'RecordsList',
                path: 'list',
              },
            ],
          },
        ],
      },
    ] as RouteRecordRaw[];

    const generatedRoutes = await generateRoutesByFrontend(
      routes,
      [],
      undefined,
      ['resource:record:read'],
    );

    expect(generatedRoutes).toEqual([
      expect.objectContaining({
        name: 'Resources',
        redirect: '/resources/records/list',
        children: [
          expect.objectContaining({
            name: 'Records',
            redirect: '/resources/records/list',
            children: [
              expect.objectContaining({
                name: 'RecordsList',
              }),
            ],
          }),
        ],
      }),
    ]);
  });

  it('should rewrite a parent redirect to the first accessible hidden child', async () => {
    const routes = [
      {
        meta: { permissionCode: 'resource:catalog:read' },
        name: 'Catalog',
        path: '/resources/catalog',
        redirect: '/resources/catalog/list',
        children: [
          {
            meta: { permissionCode: 'resource:catalog:read' },
            name: 'CatalogList',
            path: 'list',
          },
          {
            meta: { permissionCode: 'resource:catalog:stats' },
            name: 'CatalogStats',
            path: 'stats',
          },
        ],
      },
    ] as RouteRecordRaw[];

    const generatedRoutes = await generateRoutesByFrontend(
      routes,
      [],
      undefined,
      ['resource:catalog:stats'],
    );

    expect(generatedRoutes).toEqual([
      expect.objectContaining({
        name: 'Catalog',
        redirect: '/resources/catalog/stats',
        children: [
          expect.objectContaining({
            name: 'CatalogStats',
          }),
        ],
      }),
    ]);
  });
});
