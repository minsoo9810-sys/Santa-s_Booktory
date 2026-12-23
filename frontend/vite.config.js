import { fileURLToPath } from 'node:url';
import babel from '@rolldown/plugin-babel';
import react, { reactCompilerPreset } from '@vitejs/plugin-react';
import { defineConfig } from 'vite';

// 브라우저는 Vite와 같은 주소로 /api를 부르고, Vite가 실행 중인 Django에 전달합니다.
const proxy = { '/api': { target: 'http://127.0.0.1:8000', changeOrigin: false } };

export default defineConfig({
  plugins: [react(), babel({ presets: [reactCompilerPreset()] })],
  base: './',
  build: { assetsInlineLimit: 400000 },
  publicDir: '../shared/public',
  server: {
    fs: { allow: [fileURLToPath(new URL('..', import.meta.url))] },
    proxy,
  },
  preview: { proxy },
});
