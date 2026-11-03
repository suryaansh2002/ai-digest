import { mergeConfig } from 'vite';
import { fileURLToPath } from 'node:url';
import app from './vite.config';

// The coordinator provides only this run's local public settings. No personal dotenv.
export default mergeConfig(app, {
  envDir: false,
  // node_modules is a junction into the workspace; keep optimizer writes in the owned copy.
  cacheDir: '.vite-browser',
  // Linked font assets resolve outside the temporary source copy.
  server: { fs: { allow: [fileURLToPath(new URL('./node_modules', import.meta.url))] } },
  define: process.env.POCKET_E2E_UPDATE_VERSION
    ? { __APP_VERSION__: JSON.stringify(process.env.POCKET_E2E_UPDATE_VERSION) }
    : {},
});
