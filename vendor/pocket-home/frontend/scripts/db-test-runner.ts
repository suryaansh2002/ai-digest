import { randomUUID } from 'node:crypto';
import { spawnSync } from 'node:child_process';
import { readFileSync, readdirSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';

type CommandOptions = { input?: string; timeout?: number };
export type DockerCommand = (args: string[], options?: CommandOptions) => string;

/** No shell interpolation: SQL goes to stdin, arguments are passed directly to Docker. */
export const dockerCommand: DockerCommand = (args, options = {}) => {
  const result = spawnSync('docker', args, {
    encoding: 'utf8',
    timeout: options.timeout ?? 60_000,
    input: options.input,
    windowsHide: true,
    maxBuffer: 10 * 1024 * 1024,
  });
  if (result.error || result.status !== 0) {
    throw new Error(
      `docker ${args.join(' ')} failed: ${result.error?.message ?? result.stderr ?? result.stdout}`,
    );
  }
  return result.stdout;
};

export type DatabaseTestOptions = {
  command?: DockerCommand;
  log?: (message: string) => void;
  wait?: () => void;
  readinessAttempts?: number;
};

export function runDatabaseTests({
  command = dockerCommand,
  log = console.log,
  wait = () => Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, 1000),
  readinessAttempts = 30,
}: DatabaseTestOptions = {}) {
  // Every invocation owns its container. Never remove another run's container.
  const name = `pocket-pgtest-${randomUUID()}`;
  const root = fileURLToPath(new URL('../../backend/supabase/', import.meta.url));
  const migrations = readdirSync(join(root, 'migrations'))
    .filter((file) => file.endsWith('.sql'))
    .sort()
    .map((file) => join('migrations', file));
  const tests = readdirSync(join(root, 'tests'))
    .filter((file) => file.endsWith('_test.sql'))
    .sort()
    .map((file) => join('tests', file));
  const files = [join('tests', 'stubs.sql'), ...migrations, 'seed_catalog.sql', ...tests];

  try {
    command(['info', '--format', '{{.ServerVersion}}'], { timeout: 5000 });
  } catch {
    throw new Error('Database tests require a running Docker engine. Start Docker and retry.');
  }

  let created = false;
  let cleanupError: Error | undefined;
  try {
    command(
      [
        'run',
        '--detach',
        '--rm',
        '--name',
        name,
        '--env',
        'POSTGRES_PASSWORD=pocket-test-only',
        'postgres:16-alpine',
      ],
      { timeout: 180_000 },
    );
    created = true;
    let ready = false;
    for (let attempt = 0; attempt < readinessAttempts; attempt++) {
      try {
        // The temporary init server only listens on a Unix socket; TCP confirms
        // that the final server is ready before migrations begin.
        command(
          ['exec', name, 'psql', '-X', '-h', '127.0.0.1', '-U', 'postgres', '-c', 'select 1'],
          {
            timeout: 2000,
          },
        );
        ready = true;
        break;
      } catch {
        if (attempt + 1 < readinessAttempts) wait();
      }
    }
    if (!ready)
      throw new Error(`Postgres did not become ready after ${readinessAttempts} attempts.`);

    for (const file of files) {
      log(`Database: ${file}`);
      // A migration is atomic, not just fail-fast. SQL suites manage their own
      // BEGIN/ROLLBACK and must not be nested in psql's transaction wrapper.
      const output = command(
        [
          'exec',
          '-i',
          name,
          'psql',
          '-X',
          '-U',
          'postgres',
          '-v',
          'ON_ERROR_STOP=1',
          '-q',
          ...(migrations.includes(file) ? ['--single-transaction'] : []),
        ],
        { input: readFileSync(join(root, file), 'utf8') },
      );
      if (output.trim()) log(output.trim());
    }
  } catch (error) {
    if (created) {
      try {
        log(command(['logs', name], { timeout: 5000 }));
      } catch {
        /* keep the original error */
      }
    }
    throw error;
  } finally {
    if (created) {
      try {
        command(['rm', '--force', name], { timeout: 10_000 });
      } catch (error) {
        cleanupError = error instanceof Error ? error : new Error(String(error));
        log(`Container cleanup also failed: ${String(error)}`);
      }
    }
  }
  if (cleanupError) throw cleanupError;
  log('All database checks passed.');
}
