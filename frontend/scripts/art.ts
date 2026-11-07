import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { findPython } from './python-command';

// The image toolchain can have its own venv without replacing the integration venv.
const python = findPython({ ...process.env, POCKET_TEST_PYTHON: process.env.POCKET_ART_PYTHON });
if (!python) throw new Error('Python is required; see art/README.md');
const mode = process.argv[2];
if (mode !== 'test' && mode !== 'export' && mode !== 'facings' && mode !== 'characters')
  throw new Error('Expected art mode: test, export, facings or characters');
const args =
  mode === 'test'
    ? ['-I', '-m', 'unittest', 'discover', '-s', 'scripts/tests', '-p', 'test_*.py']
    : mode === 'characters'
      ? ['-I', 'scripts/package_characters.py', ...process.argv.slice(3)]
      : [
          '-I',
          'scripts/process_art.py',
          mode === 'facings' ? '--facings' : '--rooms',
          ...process.argv.slice(3),
        ];
const result = spawnSync(python, args, {
  cwd: fileURLToPath(new URL('..', import.meta.url)),
  stdio: 'inherit',
  windowsHide: true,
});
if (result.error) throw result.error;
process.exit(result.status ?? 1);
