import { readFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

import { describe, expect, it } from 'vitest';

const currentDir = dirname(fileURLToPath(import.meta.url));

function readProjectFile(relativePath: string) {
  return readFileSync(resolve(currentDir, relativePath), 'utf8');
}

describe('默认端口配置契约', () => {
  it('前端默认使用 40000，后端默认使用 40001，统计后台默认使用 40002', () => {
    const rootEnvExample = readProjectFile('../../../../../../.env.example');
    const developmentEnv = readProjectFile('../../../.env.development');
    const viteConfig = readProjectFile('../../../vite.config.ts');

    expect(rootEnvExample).toMatch(/^FRONTEND_PORT=40000$/m);
    expect(rootEnvExample).toMatch(/^BACKEND_PORT=40001$/m);
    expect(rootEnvExample).toMatch(/^ANALYTICS_PORT=40002$/m);
    expect(developmentEnv).toMatch(/^VITE_PORT=40000$/m);
    expect(viteConfig).toContain('?? 40_001');
  });

  it('容器映射和前端反向代理使用相同默认端口', () => {
    const compose = readProjectFile('../../../../../../docker-compose.yml');
    const nginx = readProjectFile('../../../../../nginx.docker.conf');

    expect(compose).toContain(`\${BACKEND_PORT:-40001}:40001`);
    expect(compose).toContain(`\${FRONTEND_PORT:-40000}:80`);
    expect(compose).toContain(`127.0.0.1:\${ANALYTICS_PORT:-40002}:8080`);
    expect(nginx).toContain('proxy_pass http://backend:40001/api/;');
  });
});
