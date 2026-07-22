import { existsSync, readFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

import { describe, expect, it } from 'vitest';

const currentDir = dirname(fileURLToPath(import.meta.url));

function projectPath(relativePath: string) {
  return resolve(currentDir, relativePath);
}

function readProjectFile(relativePath: string) {
  return readFileSync(projectPath(relativePath), 'utf8');
}

describe('docker 部署契约', () => {
  it('compose 使用固定项目名、生产配置和可扩展服务名', () => {
    const compose = readProjectFile('../../../../../../docker-compose.yml');

    expect(compose).toContain('name: grid-backtest');
    expect(compose).toContain('APP_ENV: prod');
    expect(compose).toContain(`WEB_CONCURRENCY: \${WEB_CONCURRENCY:-1}`);
    expect(compose).toContain(
      `SQLITE_TIMEOUT_SECONDS: \${SQLITE_TIMEOUT_SECONDS:-20}`,
    );
    expect(compose).not.toContain('container_name:');
  });

  it('前端镜像只使用主 Dockerfile 和带 API 反代的 Nginx 配置', () => {
    const packageJson = readProjectFile('../../../../../package.json');
    const nginx = readProjectFile('../../../../../nginx.docker.conf');

    expect(packageJson).toContain(
      '"build:docker": "docker build -f Dockerfile -t grid-backtest-frontend:local ."',
    );
    expect(nginx).toContain('proxy_pass http://backend:40001/api/;');
    expect(nginx).toContain('proxy_read_timeout 125s;');
    expect(
      existsSync(projectPath('../../../../../scripts/deploy/Dockerfile')),
    ).toBe(false);
    expect(
      existsSync(projectPath('../../../../../scripts/deploy/nginx.conf')),
    ).toBe(false);
  });

  it('后端镜像使用依赖锁和真实就绪检查', () => {
    const dockerfile = readProjectFile('../../../../../../backend/Dockerfile');

    expect(dockerfile).toContain(
      'COPY backend/pyproject.toml backend/uv.lock ./',
    );
    expect(dockerfile).toContain(
      'uv sync --frozen --no-dev --no-install-project',
    );
    expect(dockerfile).toContain('http://127.0.0.1:40001/ready');
    expect(dockerfile).not.toContain('pip install .');
  });
});
