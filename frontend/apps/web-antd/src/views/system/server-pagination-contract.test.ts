import { readFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

import { describe, expect, it } from 'vitest';

const currentDir = dirname(fileURLToPath(import.meta.url));

function readSource(relativePath: string) {
  return readFileSync(resolve(currentDir, relativePath), 'utf8');
}

describe('管理页面服务端分页接线', () => {
  it('用户管理通过 pagination.onChange 单次更新页码并重置查询页', () => {
    const source = readSource('users/index.vue');

    expect(source).toContain('onChange: handlePaginationChange');
    expect(source).toContain('resolveServerPaginationChange(');
    expect(source).toContain('@press-enter="queryUsers"');
    expect(source).toContain('@click="queryUsers"');
    expect(source).not.toContain('@change="handleTableChange"');
  });

  it('权限用户授权同步页码和每页条数且不重复绑定 Table change', () => {
    const source = readSource('permissions/index.vue');

    expect(source).toContain('onChange: handleUserPaginationChange');
    expect(source).toContain('resolveServerPaginationChange(');
    expect(source).toContain('page_size: userPagination.pageSize');
    expect(source).toContain('@press-enter="queryUsers"');
    expect(source).not.toContain('userPagination.current = pager.current');
  });
});
