import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { findPython } from './python-command';

const python = findPython(process.env);
if (!python) {
  console.error(
    'Cannot start browser tests: neither `python` nor `python3` was found. Install Python 3.11+ ' +
      'with the test dependencies, or set POCKET_TEST_PYTHON to its executable path.',
  );
  process.exit(1);
}

const result = spawnSync(python, ['-m', 'integration.run_browser', ...process.argv.slice(2)], {
  cwd: fileURLToPath(new URL('../../backend', import.meta.url)),
  stdio: 'inherit',
  windowsHide: true,
});
if (result.error)
  console.error(
    'Cannot start browser tests. Activate the Python test environment.',
    result.error.message,
  );
process.exit(result.status ?? 1);
