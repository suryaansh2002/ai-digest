import { render } from '@testing-library/react';
import { expect, it } from 'vitest';
import { CharacterIcon } from '../src/ui/CharacterIcon';

it.each([
  ['char_01', 16, '-288px 0px', '/assets/limezu/characters/GuyBlonde_idle_anim.png'],
  ['char_05', 32, '-384px 0px', '/assets/characters/bumblebee/v1/ari-everyday-idle.png'],
])(
  'uses the native down-facing frame and shared feet box for %s',
  (character, width, position, url) => {
    const { container } = render(<CharacterIcon character={character} accent="#E8527A" />);
    const box = container.firstElementChild as HTMLElement;
    const pixels = box.lastElementChild as HTMLElement;
    expect(box.style.width).toBe('96px');
    expect(box.style.height).toBe('96px');
    expect(pixels.style.width).toBe(`${width}px`);
    expect(pixels.style.backgroundImage).toContain(url);
    expect(pixels.style.backgroundPosition).toBe(position);
    expect(pixels.style.imageRendering).toBe('pixelated');
  },
);
