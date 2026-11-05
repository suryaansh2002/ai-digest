import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// Standalone audio proof only: no app entry, dotenv, PWA, API or database.
export default defineConfig({
  envDir: false,
  plugins: [react()],
  cacheDir: 'test-results/audio-vite-cache',
  optimizeDeps: { entries: ['audio-e2e/index.html'] },
  server: { host: '127.0.0.1', port: 4181, strictPort: true },
});
