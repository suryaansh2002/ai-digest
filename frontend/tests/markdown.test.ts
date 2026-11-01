import { describe, expect, it } from 'vitest';
import { parseInline, parseMarkdown } from '../src/lib/markdown';

describe('markdown reader', () => {
  it('reads headings, lists, tables and inline styles', () => {
    const blocks = parseMarkdown(
      '# Title\n\nSome **bold** and `code`.\n\n- one\n- two\n\n1. a\n2. b\n\n| A | B |\n|---|---|\n| 1 | 2 |\n\n---\n',
    );
    expect(blocks.map((b) => b.kind)).toEqual([
      'heading',
      'paragraph',
      'list',
      'list',
      'table',
      'rule',
    ]);
    expect(blocks[0]).toMatchObject({ kind: 'heading', level: 1, text: 'Title', id: 'title' });
    expect(blocks[2]).toMatchObject({ kind: 'list', ordered: false });
    expect(blocks[3]).toMatchObject({ kind: 'list', ordered: true });
    expect(blocks[4]).toMatchObject({ kind: 'table' });
    expect(parseInline('a **b** `c` *d*').map((p) => p.kind)).toEqual([
      'text',
      'bold',
      'text',
      'code',
      'text',
      'italic',
    ]);
  });
  it('never produces HTML: markup in the source stays as plain text', () => {
    const [b] = parseMarkdown('<script>alert(1)</script> and <img src=x onerror=1>');
    expect(b.kind).toBe('paragraph');
    expect(JSON.stringify(b)).toContain('<script>');
    expect(JSON.stringify(b)).not.toContain('"kind":"html"');
  });
  it('drops HTML comments (the catalog markers)', () => {
    expect(parseMarkdown('<!-- CATALOG:START -->\n<!-- CATALOG:END -->')).toEqual([]);
  });
});
