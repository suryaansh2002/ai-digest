import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// Standalone renderer proof: no dotenv, PWA plugin, authentication or database.
export default defineConfig({
  envDir: false,
  plugins: [react()],
  cacheDir: 'test-results/art-vite-cache',
  // Scan only this fixture; the product entry also imports the intentionally absent PWA plugin.
  optimizeDeps: {
    entries: [
      'art-e2e/index.html',
      'art-e2e/layouts.html',
      'art-e2e/rotations.html',
      'art-e2e/movement.html',
      'art/wardrobe-spike/index.html',
    ],
  },
  define: {
    'import.meta.env.VITE_SUPABASE_URL': JSON.stringify('http://127.0.0.1:1'),
    'import.meta.env.VITE_SUPABASE_ANON_KEY': JSON.stringify('standalone-fixture-only'),
  },
  server: { host: '127.0.0.1', port: 4179, strictPort: true },
});
