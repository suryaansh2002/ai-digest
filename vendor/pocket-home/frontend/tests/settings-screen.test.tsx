import { act, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import * as history from '../src/data/notificationHistory';
import { SettingsScreen } from '../src/features/settings/SettingsScreen';
import { useOnline } from '../src/lib/online';
import { useSettings } from '../src/lib/settings';
import { useSession } from '../src/data/session';
import { componentHome } from './support/components';
import { apiError, jsonResponse, mockHttp, type HttpCall } from './support/http';

let home: ReturnType<typeof componentHome>;
let calls: HttpCall[];
beforeEach(() => {
  home = componentHome();
  vi.stubGlobal('matchMedia', vi.fn().mockReturnValue({ matches: false }));
  calls = mockHttp(({ url }) => {
    if (url.pathname.endsWith('/profiles')) return new Response(null, { status: 204 });
    return jsonResponse({ status: 'ok', version: 'test', user_id: home.profile.id });
  });
});

async function showSettings() {
  const onClose = vi.fn();
  await act(async () => {
    render(<SettingsScreen onClose={onClose} />);
  });
  return onClose;
}

describe('settings form and device preferences', () => {
  it('offers eight named native radio choices and supports arrow-key selection', async () => {
    const user = userEvent.setup();
    await showSettings();
    const choices = screen.getByRole('group', { name: 'Character' });
    expect(choices).toBeInTheDocument();
    expect(screen.getAllByRole('radio')).toHaveLength(8);
    const ari = screen.getByRole('radio', { name: 'Ari' });
    await user.click(ari);
    await user.keyboard('{ArrowRight}');
    expect(screen.getByRole('radio', { name: 'Bea' })).toBeChecked();
    expect(home.profile.character_key).toBe('char_01');
    expect(calls.filter((call) => call.method === 'PATCH')).toHaveLength(0);
    await user.click(screen.getByRole('button', { name: 'Save profile' }));
    expect(await screen.findByRole('status')).toHaveTextContent('Saved.');
    expect(calls.find((call) => call.method === 'PATCH')?.body).toMatchObject({
      character_key: 'char_06',
    });
  });

  it('preserves unknown future keys during unrelated profile edits', async () => {
    useSession.setState({ profile: { ...home.profile, character_key: 'char_99' } });
    const user = userEvent.setup();
    await showSettings();
    expect(screen.getByText(/Your saved look is from a newer version/)).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Colour #7FD6B2' }));
    await user.click(screen.getByRole('button', { name: 'Save profile' }));
    expect(await screen.findByRole('status')).toHaveTextContent('Saved.');
    expect(calls.find((call) => call.method === 'PATCH')?.body).not.toHaveProperty('character_key');
  });

  it('keeps a failed new character selection as a draft and retries explicitly', async () => {
    const user = userEvent.setup();
    await showSettings();
    mockHttp(() => apiError());
    await user.click(screen.getByRole('radio', { name: 'Noor' }));
    await user.click(screen.getByRole('button', { name: 'Save profile' }));
    expect(await screen.findByRole('status')).toHaveTextContent("Couldn't save. Try again.");
    expect(screen.getByRole('radio', { name: 'Noor' })).toBeChecked();
    expect(useSession.getState().profile?.character_key).toBe('char_01');
    expect(home.refresh).not.toHaveBeenCalled();
    const retry = mockHttp(() => new Response(null, { status: 204 }));
    await user.click(screen.getByRole('button', { name: 'Save profile' }));
    expect(await screen.findByRole('status')).toHaveTextContent('Saved.');
    expect(retry.find((call) => call.method === 'PATCH')?.body).toMatchObject({
      character_key: 'char_08',
    });
    expect(home.refresh).toHaveBeenCalledOnce();
  });

  it('keeps required artwork attribution and licence links accessible in About', async () => {
    await showSettings();
    expect(screen.getByRole('link', { name: 'Character sources and licence' })).toHaveAttribute(
      'href',
      '/assets/characters/bumblebee/v1/NOTICE.txt',
    );
    expect(screen.getByRole('link', { name: 'Antea' })).toHaveAttribute(
      'href',
      'https://stcrbcn.itch.io/furniture-office-set',
    );
    expect(screen.getByRole('link', { name: 'CC BY 4.0' })).toHaveAttribute(
      'href',
      'https://creativecommons.org/licenses/by/4.0/',
    );
    expect(screen.getByRole('link', { name: 'Sources, changes and permissions' })).toHaveAttribute(
      'href',
      '/assets/rooms/NOTICE.txt',
    );
  });

  it('saves a trimmed profile with the selected avatar/colour and refreshes the session', async () => {
    const user = userEvent.setup();
    await showSettings();
    await user.clear(screen.getByLabelText('Display name'));
    await user.type(screen.getByLabelText('Display name'), '  Ada Lovelace  ');
    await user.click(screen.getByRole('radio', { name: 'Chloe' }));
    await user.click(screen.getByRole('button', { name: 'Colour #7FD6B2' }));
    expect(screen.getByRole('radio', { name: 'Chloe' })).toBeChecked();
    expect(screen.getByRole('button', { name: 'Colour #7FD6B2' })).toHaveAttribute(
      'aria-pressed',
      'true',
    );
    await user.click(screen.getByRole('button', { name: 'Save profile' }));
    expect(await screen.findByRole('status')).toHaveTextContent('Saved.');
    const update = calls.find((call) => call.url.pathname.endsWith('/profiles'));
    expect(update).toMatchObject({
      method: 'PATCH',
      body: { display_name: 'Ada Lovelace', character_key: 'char_03', accent_color: '#7FD6B2' },
    });
    expect(update?.url.searchParams.get('id')).toBe(`eq.${home.profile.id}`);
    expect(home.refresh).toHaveBeenCalledOnce();
  });

  it('requires a display name before saving', async () => {
    const user = userEvent.setup();
    await showSettings();
    await user.clear(screen.getByLabelText('Display name'));
    await user.click(screen.getByRole('button', { name: 'Save profile' }));
    expect(calls.some((call) => call.url.pathname.endsWith('/profiles'))).toBe(false);
    expect(home.refresh).not.toHaveBeenCalled();
  });

  it('reports a refused profile save and keeps the entered values for retry', async () => {
    const user = userEvent.setup();
    await showSettings();
    mockHttp(() => apiError());
    await user.clear(screen.getByLabelText('Display name'));
    await user.type(screen.getByLabelText('Display name'), 'New name');
    await user.click(screen.getByRole('button', { name: 'Save profile' }));
    expect(await screen.findByRole('status')).toHaveTextContent("Couldn't save. Try again.");
    expect(screen.getByLabelText('Display name')).toHaveValue('New name');
    expect(home.refresh).not.toHaveBeenCalled();
  });

  it('disables profile saving offline while retaining local sound/motion preferences', async () => {
    const user = userEvent.setup();
    useOnline.setState({ online: false });
    await showSettings();
    const save = screen.getByRole('button', { name: 'Save profile' });
    expect(save).toBeDisabled();
    await user.click(save);
    expect(calls.some((call) => call.url.pathname.endsWith('/profiles'))).toBe(false);
    await user.click(screen.getByRole('switch', { name: 'Sound effects' }));
    await user.selectOptions(screen.getByRole('combobox', { name: 'Animations' }), 'reduce');
    expect(useSettings.getState()).toEqual({
      sound: false,
      motion: 'reduce',
      effectsVolume: 0.3,
      footsteps: false,
      tellPartnerWhenHome: true,
      tellPartnerWhenSleeping: true,
    });
    expect(document.documentElement).toHaveAttribute('data-motion', 'reduce');
    expect(JSON.parse(localStorage.getItem('pocket-home.settings')!)).toEqual({
      sound: false,
      motion: 'reduce',
      effectsVolume: 0.3,
      footsteps: false,
      tellPartnerWhenHome: true,
      tellPartnerWhenSleeping: true,
    });
    act(() => useOnline.setState({ online: true }));
    expect(save).toBeEnabled();
  });

  it('copies the invite code and acknowledges success', async () => {
    const user = userEvent.setup();
    const copy = vi.spyOn(navigator.clipboard, 'writeText').mockResolvedValue(undefined);
    await showSettings();
    await user.click(screen.getByRole('button', { name: 'Copy' }));
    expect(copy).toHaveBeenCalledExactlyOnceWith(home.room.invite_code);
    expect(screen.getByRole('button', { name: 'Copied' })).toBeInTheDocument();
  });

  it('keeps the invite code available when clipboard access is refused', async () => {
    const user = userEvent.setup();
    vi.spyOn(navigator.clipboard, 'writeText').mockRejectedValue(new Error('blocked'));
    await showSettings();
    await user.click(screen.getByRole('button', { name: 'Copy' }));
    expect(screen.getByRole('status')).toHaveTextContent(`Your code is ${home.room.invite_code}`);
  });

  it('lets me stop telling my partner when I go to bed, and remembers it', async () => {
    const user = userEvent.setup();
    await showSettings();
    const toggle = screen.getByRole('switch', { name: /Tell Ben when I go to bed/ });
    expect(toggle).toBeChecked();
    await user.click(toggle);
    expect(toggle).not.toBeChecked();
    expect(JSON.parse(localStorage.getItem('pocket-home.settings')!).tellPartnerWhenSleeping).toBe(
      false,
    );
    await user.click(toggle);
    expect(toggle).toBeChecked();
  });

  it('lets me stop telling my partner when I come home, and remembers it', async () => {
    const user = userEvent.setup();
    await showSettings();
    const toggle = screen.getByRole('switch', { name: /Tell Ben when I come home/ });
    expect(toggle).toBeChecked();
    await user.click(toggle);
    expect(toggle).not.toBeChecked();
    expect(JSON.parse(localStorage.getItem('pocket-home.settings')!).tellPartnerWhenHome).toBe(
      false,
    );
    await user.click(toggle);
    expect(toggle).toBeChecked();
  });

  it('opens the notification history from Notifications and comes back to settings', async () => {
    const user = userEvent.setup();
    vi.spyOn(history, 'loadHistory').mockResolvedValue([]);
    const onClose = await showSettings();
    await user.click(screen.getByRole('button', { name: 'Notification history' }));
    expect(await screen.findByText('Nothing here yet')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Back' }));
    expect(screen.getByRole('region', { name: 'Notifications' })).toBeInTheDocument();
    expect(onClose).not.toHaveBeenCalled();
  });

  it('opens the real guide and returns to settings without closing the app settings', async () => {
    const user = userEvent.setup();
    const onClose = await showSettings();
    await user.click(screen.getByRole('button', { name: 'How Pocket Home works' }));
    expect(screen.getByRole('article')).toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: 'Settings', level: 1 })).not.toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Back' }));
    expect(screen.getByRole('heading', { name: 'Settings', level: 1 })).toBeInTheDocument();
    expect(onClose).not.toHaveBeenCalled();
    await user.click(screen.getByRole('button', { name: 'Done' }));
    expect(onClose).toHaveBeenCalledOnce();
  });

  it('signs out explicitly from settings', async () => {
    const user = userEvent.setup();
    await showSettings();
    await user.click(screen.getByRole('button', { name: 'Sign out' }));
    expect(home.signOut).toHaveBeenCalledOnce();
  });
});
