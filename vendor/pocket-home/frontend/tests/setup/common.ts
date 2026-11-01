import { afterEach, beforeEach, vi } from 'vitest';
import type { StateCreator } from 'zustand';

const { resetStores } = vi.hoisted(() => ({ resetStores: new Set<() => void>() }));

// Capture the initial state of every store, without importing the whole application.
vi.mock('zustand', async (importOriginal) => {
  const actual = await importOriginal<typeof import('zustand')>();
  function createStore<T>(initializer: StateCreator<T>) {
    const store = actual.create(initializer);
    resetStores.add(() => store.setState(store.getInitialState(), true));
    return store;
  }
  return {
    ...actual,
    create: (<T>(initializer?: StateCreator<T>) =>
      initializer ? createStore(initializer) : createStore) as typeof actual.create,
  };
});

beforeEach(() => {
  vi.stubGlobal(
    'fetch',
    vi.fn(() => {
      throw new Error('Unexpected fetch in a unit test. Mock the HTTP boundary explicitly.');
    }),
  );
});

afterEach(() => {
  for (const reset of resetStores) reset();
  if (vi.isFakeTimers()) vi.clearAllTimers();
  vi.useRealTimers();
});
