import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

const CLOUD_RUN_API_URL = 'https://newlife-watch-lm6fxcg6lq-ue.a.run.app';

export default defineConfig(({ mode }) => {
  const apiTarget =
    process.env.VITE_API_TARGET ||
    (mode === 'cloud' ? CLOUD_RUN_API_URL : 'http://localhost:8080');

  return {
    plugins: [react()],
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
