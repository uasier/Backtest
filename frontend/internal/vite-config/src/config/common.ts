import type { UserConfig } from 'vite';

async function getCommonConfig(): Promise<UserConfig> {
  return {
    build: {
      chunkSizeWarningLimit: 1000,
      reportCompressedSize: true,
      sourcemap: false,
    },
  };
}

export { getCommonConfig };
