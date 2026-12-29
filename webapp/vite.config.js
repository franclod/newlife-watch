import { readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { gzipSync } from 'node:zlib';
import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

const CLOUD_RUN_API_URL = 'https://newlife-watch-lm6fxcg6lq-ue.a.run.app';

export default defineConfig(({ mode }) => {
  const apiTarget =
    process.env.VITE_API_TARGET ||
    (mode === 'cloud' ? CLOUD_RUN_API_URL : 'http://localhost:8080');

  return {
    plugins: [react(), {
      name: 'precompress-assets',
      apply: 'build',
      writeBundle({ dir }, bundle) {
        for (const name of Object.keys(bundle)) {
          if (!/\.(js|css)$/.test(name)) continue;
          const file = join(dir, name);
          writeFileSync(file + '.gz', gzipSync(readFileSync(file), { level: 9 }));
        }
      },
    }],
    server: {
      host: 'localhost',
      port: 5173,
      proxy: {
        '/api': {
          target: apiTarget,
          changeOrigin: true,
          secure: true,
        },
      },
    },
    build: {
      outDir: 'dist',
      emptyOutDir: true,
    },
  };
});
