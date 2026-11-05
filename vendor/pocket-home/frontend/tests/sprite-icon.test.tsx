import { render } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { CatalogIcon, SpriteIcon } from '../src/ui/SpriteIcon';
import { preparedSprite } from '../src/game/itemSheets';
import type { CatalogEntry } from '../src/game/catalog';

const fridge: CatalogEntry = {
  key: 'kitchen_fridge',
  name: 'Cream fridge',
  kind: 'furniture',
  price: 140,
  purchasable: true,
  ...preparedSprite('kitchen_fridge'),
};

describe('catalogue sprite icons', () => {
  it('uses the prepared sheet and source crop, then returns to the old sheet', () => {
    const { container, rerender } = render(<CatalogIcon entry={fridge} box={56} />);
    const crop = container.querySelector<HTMLElement>('[style*="background-image"]')!;
    expect(crop.style.backgroundImage).toContain('/assets/rooms/furniture.png');
    expect(crop.style.backgroundPosition).toBe(`-${fridge.sprite!.x}px -${fridge.sprite!.y}px`);
    expect(crop.style.width).toBe(`${fridge.sprite!.w}px`);
    expect(crop.style.height).toBe(`${fridge.sprite!.h}px`);
    rerender(<SpriteIcon itemKey="sofa_cream" />);
    expect(
      container.querySelector<HTMLElement>('[style*="background-image"]')!.style.backgroundImage,
    ).toContain('/assets/limezu/interiors.png');
  });

  it('preserves theme previews and the unknown-item placeholder', () => {
    const { container, rerender } = render(<SpriteIcon itemKey="floor_default" />);
    expect(container.querySelectorAll('[style*="room_builder.png"]')).toHaveLength(4);
    rerender(<SpriteIcon itemKey="unknown-key" box={56} />);
    expect(container.querySelector('[style*="background-image"]')).toBeNull();
    expect(container.firstElementChild).toHaveStyle({ width: '56px', height: '56px' });
  });
});
