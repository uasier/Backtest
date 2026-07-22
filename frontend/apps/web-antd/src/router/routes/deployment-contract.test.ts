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
    const dockerfile = readProjectFile('../../../../../Dockerfile');
    const nginx = readProjectFile('../../../../../nginx.docker.conf');

    expect(packageJson).toContain(
      '"build:docker": "docker build -f Dockerfile -t grid-backtest-frontend:local ."',
    );
    expect(nginx).toContain('proxy_pass http://backend:40001/api/;');
    expect(nginx).toContain('proxy_read_timeout 125s;');
    expect(dockerfile).toContain(
      'COPY nginx.docker.conf /etc/nginx/templates/default.conf.template',
    );
    expect(
      existsSync(projectPath('../../../../../scripts/deploy/Dockerfile')),
    ).toBe(false);
    expect(
      existsSync(projectPath('../../../../../scripts/deploy/nginx.conf')),
    ).toBe(false);
  });

  it('goatcounter 使用固定镜像、幂等初始化和独立持久卷', () => {
    const compose = readProjectFile('../../../../../../docker-compose.yml');

    expect(compose).toContain('image: arp242/goatcounter:2.7.0');
    expect(compose).toContain('goatcounter db show site');
    expect(compose).toContain('goatcounter db create site');
    expect(compose).toContain('condition: service_completed_successfully');
    expect(compose).toContain(
      'analytics_data:/home/goatcounter/goatcounter-data',
    );
    expect(compose).toContain('http://127.0.0.1:8080/status');
    expect(compose).toContain(`127.0.0.1:\${ANALYTICS_PORT:-40002}:8080`);
  });

  it('公开入口只同源代理 GoatCounter 采集端点', () => {
    const compose = readProjectFile('../../../../../../docker-compose.yml');
    const nginx = readProjectFile('../../../../../nginx.docker.conf');

    expect(compose).toContain('NGINX_ENVSUBST_FILTER: ^ANALYTICS_VHOST$');
    expect(nginx).toContain('resolver 127.0.0.11');
    expect(nginx).toContain('location = /analytics/count.js');
    expect(nginx).toContain('location = /analytics/count');
    expect(nginx).toContain(`proxy_set_header Host \${ANALYTICS_VHOST};`);
    expect(nginx).not.toContain('location /analytics/');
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
