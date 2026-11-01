import { describe, expect, it, vi } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';

describe('DOM test environment', () => {
  it('discovers and transforms TSX tests', () => {
    document.body.innerHTML = renderToStaticMarkup(<button type="button">Save</button>);
    expect(document.querySelector('button')?.textContent).toBe('Save');
  });

  it.each(['first', 'second'])('starts with clean browser storage and DOM (%s)', (value) => {
    expect(localStorage.length).toBe(0);
    expect(sessionStorage.length).toBe(0);
    expect(document.body.childElementCount).toBe(0);
    expect(vi.isFakeTimers()).toBe(false);
    localStorage.setItem('test', value);
    sessionStorage.setItem('test', value);
    document.body.append(document.createElement('div'));
    vi.useFakeTimers();
    setTimeout(() => {
      throw new Error('Leaked timer');
    }, 1000);
  });
});
