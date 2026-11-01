import { describe, expect, it, vi } from 'vitest';
import { runDatabaseTests, type DockerCommand } from '../scripts/db-test-runner';

function harness(implementation: DockerCommand = () => '') {
  const command = vi.fn(implementation);
  const log = vi.fn();
  const wait = vi.fn();
  const run = () => runDatabaseTests({ command, log, wait, readinessAttempts: 3 });
  return { command, log, wait, run };
}

describe('database test runner', () => {
  it('applies every migration in order and discovers every SQL suite', () => {
    const { command, run, log } = harness();
    run();
    const sql = command.mock.calls.flatMap(([, options]) =>
      options?.input ? [options.input] : [],
    );
    expect(sql).toHaveLength(17); // stubs + 10 migrations + catalog + 5 suites
    expect(
      log.mock.calls
        .flat()
        .filter((s) => s.startsWith('Database:'))
        .map((s) => s.replaceAll('\\', '/')),
    ).toEqual([
      'Database: tests/stubs.sql',
      'Database: migrations/0001_init.sql',
      'Database: migrations/0002_seed.sql',
      'Database: migrations/0003_backfill_profiles.sql',
      'Database: migrations/0004_pets_hatchable.sql',
      'Database: migrations/0005_push.sql',
      'Database: migrations/0006_start_coins_200.sql',
      'Database: migrations/0007_free_photos_no_self_reactions.sql',
      'Database: migrations/0008_multiple_posts_per_day.sql',
      'Database: migrations/0009_dog.sql',
      'Database: migrations/0010_testing_defect_fixes.sql',
      'Database: seed_catalog.sql',
      'Database: tests/pets_test.sql',
      'Database: tests/push_test.sql',
      'Database: tests/quest_rewards_test.sql',
      'Database: tests/reactions_test.sql',
      'Database: tests/rls_test.sql',
    ]);
    for (const [args, options] of command.mock.calls.filter(([, o]) => o?.input)) {
      expect(args).toContain('ON_ERROR_STOP=1');
      expect(options?.input).toBeTruthy();
    }
    expect(command.mock.calls.at(-1)?.[0].slice(0, 2)).toEqual(['rm', '--force']);
  });

  it('stops at the first SQL error and still removes its container', () => {
    const error = new Error('SQL assertion failed');
    const { command, log, run } = harness((args, options) => {
      if (options?.input) throw error;
      return args[0] === 'logs' ? 'postgres logs' : '';
    });
    expect(run).toThrow(error);
    expect(command.mock.calls.filter(([, options]) => options?.input)).toHaveLength(1);
    expect(command.mock.calls.at(-1)?.[0].slice(0, 2)).toEqual(['rm', '--force']);
    expect(log).not.toHaveBeenCalledWith('All database checks passed.');
  });

  it('fails clearly without Docker and does not remove existing containers', () => {
    const { command, run } = harness(() => {
      throw new Error('docker unavailable');
    });
    expect(run).toThrow('require a running Docker engine');
    expect(command).toHaveBeenCalledTimes(1);
  });

  it('does not clean up a container it failed to create', () => {
    const { command, run } = harness((args) => {
      if (args[0] === 'run') throw new Error('image pull failed');
      return '';
    });
    expect(run).toThrow('image pull failed');
    expect(command.mock.calls.some(([args]) => args[0] === 'rm')).toBe(false);
  });

  it('bounds readiness retries and cleans up after a timeout', () => {
    const { command, wait, run } = harness((args) => {
      if (args[0] === 'exec') throw new Error('not ready');
      return '';
    });
    expect(run).toThrow('after 3 attempts');
    expect(wait).toHaveBeenCalledTimes(2);
    expect(command.mock.calls.filter(([args]) => args[0] === 'exec')).toHaveLength(3);
    expect(command.mock.calls.at(-1)?.[0][0]).toBe('rm');
  });

  it('uses a unique container for each invocation', () => {
    const { command, run } = harness();
    run();
    run();
    const names = command.mock.calls.filter(([args]) => args[0] === 'run').map(([args]) => args[4]);
    expect(new Set(names).size).toBe(2);
  });

  it('preserves the SQL error when cleanup also fails', () => {
    const { run } = harness((args, options) => {
      if (options?.input) throw new Error('original SQL failure');
      if (args[0] === 'rm') throw new Error('cleanup failure');
      return '';
    });
    expect(run).toThrow('original SQL failure');
  });

  it('fails an otherwise successful run when cleanup fails', () => {
    const { run } = harness((args) => {
      if (args[0] === 'rm') throw new Error('cleanup failure');
      return '';
    });
    expect(run).toThrow('cleanup failure');
  });
});
