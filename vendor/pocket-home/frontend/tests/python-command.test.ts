import { describe, expect, it, vi } from 'vitest';
import { findPython } from '../scripts/python-command';

describe('browser-test Python selection', () => {
  it('uses an explicit POCKET_TEST_PYTHON exactly as given, without probing', () => {
    const works = vi.fn(() => false);
    expect(findPython({ POCKET_TEST_PYTHON: '/venv/bin/python' }, works)).toBe('/venv/bin/python');
    expect(works).not.toHaveBeenCalled();
  });

  it('prefers `python` when it runs', () => {
    expect(findPython({}, () => true)).toBe('python');
  });

  it('falls back to `python3` when `python` is missing (macOS)', () => {
    expect(findPython({}, (command) => command === 'python3')).toBe('python3');
  });

  it('reports nothing found instead of guessing', () => {
    expect(findPython({}, () => false)).toBeNull();
  });

  it('ignores an empty override', () => {
    expect(findPython({ POCKET_TEST_PYTHON: '' }, (command) => command === 'python3')).toBe(
      'python3',
    );
  });
});
