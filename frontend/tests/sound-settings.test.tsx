import { act, fireEvent, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { SoundSettings } from '../src/features/settings/SoundSettings';
import { setSound, useSettings } from '../src/lib/settings';
import * as audio from '../src/lib/sound';

describe('device audio controls', () => {
  it('has an accessible bounded volume control and remembers preferences while muted', async () => {
    const user = userEvent.setup();
    const preview = vi.spyOn(audio, 'previewSound').mockImplementation(() => {});
    render(<SoundSettings />);
    const slider = screen.getByRole('slider', { name: /Effects volume/ });
    expect(slider).toHaveValue('30');
    expect(screen.getByRole('switch', { name: 'Footsteps' })).not.toBeChecked();
    fireEvent.change(slider, { target: { value: '65' } });
    expect(slider).toHaveAttribute('aria-valuetext', '65 percent');
    expect(preview).not.toHaveBeenCalled();
    fireEvent.pointerUp(slider);
    expect(preview).toHaveBeenCalledOnce();
    await user.click(screen.getByRole('switch', { name: 'Footsteps' }));
    await user.click(screen.getByRole('switch', { name: 'Sound effects' }));
    expect(useSettings.getState()).toMatchObject({
      sound: false,
      effectsVolume: 0.65,
      footsteps: true,
    });
    expect(screen.getByRole('button', { name: 'Preview sound' })).toBeDisabled();
    expect(preview).toHaveBeenCalledOnce();
  });
  it('previews enabling immediately, without a delayed timer, and ignores focus-navigation keys', async () => {
    const preview = vi.spyOn(audio, 'previewSound').mockImplementation(() => {});
    act(() => setSound(false));
    render(<SoundSettings />);
    await userEvent.setup().click(screen.getByRole('switch', { name: 'Sound effects' }));
    expect(preview).toHaveBeenCalledOnce();
    const slider = screen.getByRole('slider');
    fireEvent.keyUp(slider, { key: 'Tab' });
    expect(preview).toHaveBeenCalledOnce();
    fireEvent.keyUp(slider, { key: 'ArrowRight' });
    expect(preview).toHaveBeenCalledTimes(2);
  });
});
