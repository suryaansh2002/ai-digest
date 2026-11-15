import { test, expect } from './helpers';
import type { Page } from '@playwright/test';
import type Phaser from 'phaser';

test.use({ debugOverlay: false });

/** Read during postrender: the default WebGL buffer may be cleared by a later task. */
const paintedRoom = (page: Page) =>
  page.evaluate(
    () =>
      new Promise<{ colors: number; error: number; lost: boolean; visible: boolean }>((resolve) => {
        const scene = window.__roomScene as unknown as Phaser.Scene;
        scene.game.events.once('postrender', () => {
          const gl = (scene.game.renderer as Phaser.Renderer.WebGL.WebGLRenderer).gl;
          const width = gl.drawingBufferWidth,
            height = gl.drawingBufferHeight;
          const pixels = new Uint8Array(width * height * 4);
          gl.readPixels(0, 0, width, height, gl.RGBA, gl.UNSIGNED_BYTE, pixels);
          const colors = new Set<number>();
          for (let i = 0; i < pixels.length; i += 16)
            colors.add(pixels[i] * 65536 + pixels[i + 1] * 256 + pixels[i + 2]);
          resolve({
            colors: colors.size,
            error: gl.getError(),
            lost: gl.isContextLost(),
            visible: scene.sys.settings.visible,
          });
        });
      }),
  );

test('the real room keeps painting through a private preview and canvas resize', async ({
  home,
  browserName,
}) => {
  const a = home.a.page;
  const before = await paintedRoom(a);
  expect(before.colors).toBeGreaterThan(10);
  await a.getByRole('button', { name: 'Shop', exact: true }).click();
  await a.getByRole('tab', { name: 'Walls', exact: true }).click();
  await a.getByRole('button', { name: 'Preview Fresh Mint', exact: true }).click();
  await a.getByRole('button', { name: 'Try in room', exact: true }).click();
  const preview = await paintedRoom(a);
  expect(preview).toMatchObject({ error: 0, lost: false, visible: true });
  expect(preview.colors).toBeGreaterThan(10);
  await a.setViewportSize({ width: 320, height: 568 });
  await expect(a.getByRole('button', { name: 'Apply style', exact: true })).toBeInViewport();
  const resized = await paintedRoom(a);
  expect(resized).toMatchObject({ error: 0, lost: false, visible: true });
  expect(resized.colors).toBeGreaterThan(10);

  // Independent, dependency-free control for the Windows WebKit display-buffer
  // bug: https://github.com/microsoft/playwright/issues/42885 . Never alter the
  // app renderer or lose/restore its context to make a screenshot look healthy.
  const control = await home.a.context.newPage();
  await control.setViewportSize({ width: 200, height: 100 });
  await control.setContent(`<body style="margin:0;background:white"><canvas width="200" height="100"></canvas><script>
    const canvas=document.querySelector('canvas'), gl=canvas.getContext('webgl');
    (function frame(){gl.clearColor(1,0,0,1);gl.clear(gl.COLOR_BUFFER_BIT);requestAnimationFrame(frame)})();
    </script>`);
  const sample = async () => {
    await control.evaluate(
      () =>
        new Promise<void>((resolve) =>
          requestAnimationFrame(() => requestAnimationFrame(() => resolve())),
        ),
    );
    const png = await control.screenshot();
    return control.evaluate(
      (encoded) =>
        new Promise<number[]>((resolve) => {
          const img = new Image();
          img.onload = () => {
            const canvas = document.createElement('canvas');
            canvas.width = img.width;
            canvas.height = img.height;
            const ctx = canvas.getContext('2d')!;
            ctx.drawImage(img, 0, 0);
            resolve([...ctx.getImageData(10, 10, 1, 1).data]);
          };
          img.src = 'data:image/png;base64,' + encoded;
        }),
      png.toString('base64'),
    );
  };
  const controlBefore = await sample();
  await control.evaluate(() => {
    document.querySelector('canvas')!.width = 180;
  });
  const controlAfter = await sample();
  expect(controlBefore).toEqual([255, 0, 0, 255]);
  await test.info().attach('rendering-diagnostics', {
    contentType: 'application/json',
    body: JSON.stringify(
      {
        browserName,
        platform: process.platform,
        before,
        preview,
        resized,
        controlBefore,
        controlAfter,
      },
      null,
      2,
    ),
  });
  await control.close();
});
