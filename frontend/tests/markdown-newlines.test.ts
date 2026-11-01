import { execFile } from 'node:child_process';
import { describe, expect, it } from 'vitest';
import type { Block } from '../src/lib/markdown';

function parseIsolated(
  markdown: string,
): Promise<{ status: 'ok'; blocks: Block[] } | { status: 'blocked' }> {
  const moduleUrl = new URL('../src/lib/markdown.ts', import.meta.url).href;
  const script = `import { parseMarkdown } from ${JSON.stringify(moduleUrl)}; process.stdout.write(JSON.stringify(parseMarkdown(${JSON.stringify(markdown)})));`;
  return new Promise((resolve, reject) => {
    // Synchronous parser loops cannot be interrupted by Vitest's in-process timeout.
    execFile(
      process.execPath,
      [
        '--experimental-strip-types',
        '--max-old-space-size=64',
        '--input-type=module',
        '-e',
        script,
      ],
      { timeout: 2000, killSignal: 'SIGKILL', windowsHide: true, maxBuffer: 32 * 1024 },
      (error, stdout, stderr) => {
        if (error) {
          if (error.killed || stderr.includes('heap out of memory')) resolve({ status: 'blocked' });
          else reject(error); // Import/runtime errors must not masquerade as REG-013.
          return;
        }
        resolve({ status: 'ok', blocks: JSON.parse(stdout) as Block[] });
      },
    );
  });
}

describe('guide line endings', () => {
  it.each(['# Title\r\rParagraph\r', '| Not a table\n'])(
    'makes progress for %j',
    async (source) => {
      const result = await parseIsolated(source);
      expect(result.status).toBe('ok');
      if (result.status === 'ok') expect(result.blocks.length).toBeGreaterThan(0);
    },
  );
  it('parses LF headings in the bounded parser process', async () => {
    expect(await parseIsolated('# Title\n\nParagraph\n')).toEqual({
      status: 'ok',
      blocks: [
        { kind: 'heading', level: 1, text: 'Title', id: 'title' },
        { kind: 'paragraph', inline: [{ kind: 'text', text: 'Paragraph' }] },
      ],
    });
  });

  it('[REG-013] parses Windows CRLF headings without hanging or exhausting memory', async () => {
    const result = await parseIsolated('# Title\r\n\r\nParagraph\r\n');
    expect(result.status).toBe('ok');
    if (result.status === 'ok') expect(result.blocks).toHaveLength(2);
  });
});
