import { spawnSync } from 'node:child_process';

const runs = (command: string) =>
  spawnSync(command, ['--version'], { stdio: 'ignore', windowsHide: true }).status === 0;

/**
 * The interpreter that runs the browser-test coordinator. An explicit POCKET_TEST_PYTHON is used
 * exactly as given (never silently replaced); otherwise `python`, then `python3` (macOS and many
 * Linux systems only ship `python3`).
 */
export function findPython(
  env: NodeJS.ProcessEnv,
  works: (command: string) => boolean = runs,
): string | null {
  if (env.POCKET_TEST_PYTHON) return env.POCKET_TEST_PYTHON;
  return ['python', 'python3'].find(works) ?? null;
}
