import type { Page, TestInfo } from '@playwright/test';
import type Phaser from 'phaser';
import { mkdir, writeFile } from 'node:fs/promises';
import { resolve } from 'node:path';
import { expect } from './helpers';

/** Preserve DOM and actual renderer evidence separately; Windows WebKit can omit WebGL in page screenshots. */
export async function captureObjectReview(page: Page, info: TestInfo, name: string, phase = 3) {
  const folder = resolve(`test-results/issue-22-phase-${phase}`, info.project.name);
  await mkdir(folder, { recursive: true });
  const frame = await page.evaluate(
    () =>
      new Promise<{ png: string; colors: number; kind: string }>((done) => {
        const capture = (source: HTMLImageElement | HTMLCanvasElement, kind: string) => {
          const canvas = document.createElement('canvas');
          canvas.width = source.width;
          canvas.height = source.height;
          const ctx = canvas.getContext('2d')!;
          ctx.drawImage(source, 0, 0);
          const pixels = ctx.getImageData(0, 0, canvas.width, canvas.height).data,
            colors = new Set<number>();
          for (let i = 0; i < pixels.length; i += 16)
            colors.add(pixels[i] * 65536 + pixels[i + 1] * 256 + pixels[i + 2]);
          done({ png: canvas.toDataURL(), colors: colors.size, kind });
        };
        const scene = window.__roomScene as unknown as Phaser.Scene | undefined;
        if (scene)
          scene.events.once('postupdate', () =>
            scene.sys.game.renderer.snapshot((image) => {
              if (image instanceof HTMLImageElement) capture(image, 'Phaser renderer snapshot');
              else done({ png: '', colors: 0, kind: 'unavailable' });
            }),
          );
        else
          requestAnimationFrame(() => {
            const source = document.querySelector('canvas')!;
            const gl = source.getContext('webgl2') ?? source.getContext('webgl');
            if (!gl) {
              capture(source, 'Canvas snapshot');
              return;
            }
            const pixels = new Uint8Array(source.width * source.height * 4);
            gl.readPixels(0, 0, source.width, source.height, gl.RGBA, gl.UNSIGNED_BYTE, pixels);
            const canvas = document.createElement('canvas');
            canvas.width = source.width;
            canvas.height = source.height;
            const ctx = canvas.getContext('2d')!,
              image = ctx.createImageData(source.width, source.height),
              row = source.width * 4;
            for (let y = 0; y < source.height; y++)
              image.data.set(
                pixels.subarray(y * row, (y + 1) * row),
                (source.height - y - 1) * row,
              );
            ctx.putImageData(image, 0, 0);
            capture(canvas, 'Production WebGL readPixels');
          });
      }),
  );
  expect(frame.colors, 'Actual room rendering must contain artwork').toBeGreaterThan(20);
  await page.screenshot({ path: resolve(folder, `${name}-page.png`), scale: 'css' });
  await writeFile(
    resolve(folder, `${name}-room.png`),
    Buffer.from(frame.png.split(',')[1], 'base64'),
  );
  await writeFile(
    resolve(folder, `${name}.json`),
    JSON.stringify(
      { colors: frame.colors, kind: frame.kind, viewport: page.viewportSize() },
      null,
      2,
    ),
  );
}
