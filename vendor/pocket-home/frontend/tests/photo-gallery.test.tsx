import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { PhotoGallery } from '../src/features/quests/PhotoGallery';
import { useQuests } from '../src/data/quests';
import { DOUBLE_TAP_MS } from '../src/lib/gestures';
import { useOnline } from '../src/lib/online';
import { makePost } from './fixtures/data';
import { componentHome } from './support/components';
import { jsonResponse, mockHttp } from './support/http';
import * as savePhotoLib from '../src/lib/savePhoto';
import * as feedback from '../src/features/decorate/editStore';

vi.mock('../src/lib/savePhoto', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../src/lib/savePhoto')>()),
  savePhoto: vi.fn(),
}));

let home: ReturnType<typeof componentHome>;
let signed: string[][];
const onClose = vi.fn();

const posts = (dir = 'g') => [
  makePost({
    id: 'a',
    user_id: home.partner.id,
    caption: 'First',
    photo_path: `${dir}/a.jpg`,
    feed_path: `${dir}/a-feed.jpg`,
  }),
  makePost({
    id: 'b',
    user_id: home.partner.id,
    caption: 'Second',
    photo_path: `${dir}/b.jpg`,
    feed_path: `${dir}/b-feed.jpg`,
  }),
  makePost({
    id: 'c',
    user_id: home.profile.id,
    caption: 'Mine',
    photo_path: `${dir}/c.jpg`,
    feed_path: `${dir}/c-feed.jpg`,
  }),
];
function open(startId = 'b') {
  return render(<PhotoGallery posts={posts()} startId={startId} onClose={onClose} />);
}
const slide = (caption: string) => screen.getByRole('group', { name: caption });
const counter = () => screen.getByText(/^\d+ \/ \d+$/).textContent;
const pointer = (
  el: Element,
  type: 'pointerDown' | 'pointerMove' | 'pointerUp',
  id: number,
  x: number,
  y: number,
) =>
  fireEvent[type](el, {
    pointerId: id,
    clientX: x,
    clientY: y,
    pointerType: 'touch',
    isPrimary: id === 1,
  });
const tap = (el: Element, x = 50, y = 50) => {
  pointer(el, 'pointerDown', 1, x, y);
  pointer(el, 'pointerUp', 1, x, y);
};

beforeEach(() => {
  home = componentHome();
  onClose.mockClear();
  signed = [];
  document.body.style.overflow = '';
  mockHttp(({ body, url }) => {
    if (url.pathname.includes('/storage/v1/object/sign')) {
      const { paths } = body as { paths: string[] };
      signed.push(paths);
      return jsonResponse(
        paths.map((path) => ({ path, signedURL: `/object/sign/${path}?token=test` })),
      );
    }
    return new Response(null, { status: 204 });
  });
});

describe('opening and moving between photos', () => {
  it('opens on the photo that was tapped, with who, when and the caption', async () => {
    open('b');
    expect(counter()).toBe('2 / 3');
    expect(screen.getByRole('dialog', { name: 'Photo' })).toBeInTheDocument();
    expect(screen.getByText('Ben')).toBeInTheDocument();
    expect(screen.getByText('Second', { selector: 'p' })).toBeInTheDocument();
    const image = await within(slide('Second')).findByRole('img', { name: 'Second' });
    expect(image).toHaveAttribute('src', expect.stringContaining('g/b.jpg?token=test'));
  });

  it('shows the sharper feed image at once underneath, and signs the neighbours too', async () => {
    // Signed links are cached for an hour, so this test uses paths nothing else has asked for.
    const dir = `fresh-${Math.random().toString(36).slice(2)}`;
    render(<PhotoGallery posts={posts(dir)} startId="b" onClose={onClose} />);
    await screen.findByRole('img', { name: 'Second' });
    const underlay = slide('Second').querySelector('img[aria-hidden]');
    expect(underlay).toHaveAttribute('src', expect.stringContaining(`${dir}/b-feed.jpg`));
    const wanted = signed.flat();
    for (const k of ['a', 'b', 'c']) expect(wanted).toContain(`${dir}/${k}.jpg`);
  });

  it('steps with the arrow keys and stops at the ends', async () => {
    const user = userEvent.setup();
    open('a');
    expect(screen.queryByRole('button', { name: 'Previous photo' })).not.toBeInTheDocument();
    await user.keyboard('{ArrowRight}');
    expect(counter()).toBe('2 / 3');
    await user.keyboard('{ArrowRight}{ArrowRight}');
    expect(counter()).toBe('3 / 3');
    expect(screen.queryByRole('button', { name: 'Next photo' })).not.toBeInTheDocument();
    await user.keyboard('{ArrowLeft}');
    expect(counter()).toBe('2 / 3');
  });

  it('steps with the previous and next buttons', async () => {
    const user = userEvent.setup();
    open('b');
    await user.click(screen.getByRole('button', { name: 'Next photo' }));
    expect(counter()).toBe('3 / 3');
    await user.click(screen.getByRole('button', { name: 'Previous photo' }));
    expect(counter()).toBe('2 / 3');
  });

  it('closes with Escape and with the Close button', async () => {
    const user = userEvent.setup();
    open();
    await user.keyboard('{Escape}');
    await user.click(screen.getByRole('button', { name: 'Close' }));
    expect(onClose).toHaveBeenCalledTimes(2);
  });

  it('still answers the keyboard after a tap has moved the focus out of the dialog', async () => {
    const user = userEvent.setup();
    open('b');
    (document.activeElement as HTMLElement).blur();
    expect(screen.getByRole('dialog')).not.toHaveFocus();
    await user.keyboard('{ArrowRight}');
    expect(counter()).toBe('3 / 3');
    await user.keyboard('{Escape}');
    expect(onClose).toHaveBeenCalledOnce();
  });

  it('keeps the same photo in view if the list changes underneath', () => {
    const view = open('b');
    const extra = makePost({ id: 'new', user_id: home.partner.id, caption: 'Newest' });
    view.rerender(<PhotoGallery posts={[extra, ...posts()]} startId="b" onClose={onClose} />);
    expect(counter()).toBe('3 / 4');
    expect(screen.getByText('Second', { selector: 'p' })).toBeInTheDocument();
  });
});

describe('the page behind and focus', () => {
  it('locks the page while open and releases it afterwards, handing focus back', () => {
    const opener = document.createElement('button');
    document.body.append(opener);
    opener.focus();
    const view = open();
    expect(document.body.style.overflow).toBe('hidden');
    expect(screen.getByRole('dialog')).toHaveFocus();
    view.unmount();
    expect(document.body.style.overflow).toBe('');
    expect(opener).toHaveFocus();
    opener.remove();
  });

  it('keeps Tab inside the gallery', async () => {
    const user = userEvent.setup();
    open('a');
    const buttons = within(screen.getByRole('dialog')).getAllByRole('button');
    buttons.at(-1)!.focus();
    await user.tab();
    expect(buttons[0]).toHaveFocus();
    await user.tab({ shift: true });
    expect(buttons.at(-1)).toHaveFocus();
  });
});

describe('reacting from the gallery', () => {
  it('offers the full set of big reaction buttons on your partner photo and reacts', async () => {
    const user = userEvent.setup();
    const calls: string[] = [];
    mockHttp(({ method, url }) => {
      if (url.pathname.includes('/storage/v1/')) return jsonResponse([]);
      calls.push(method);
      return new Response(null, { status: 204 });
    });
    open('b');
    const bar = screen.getByRole('group', { name: 'Reactions' });
    expect(within(bar).getAllByRole('button')).toHaveLength(5);
    await user.click(within(bar).getByRole('button', { name: 'React 🔥' }));
    expect(calls).toEqual(['POST']);
    expect(within(bar).getByRole('button', { name: 'React 🔥' })).toHaveAttribute(
      'aria-pressed',
      'true',
    );
    await user.click(within(bar).getByRole('button', { name: 'React 🔥' }));
    expect(calls).toEqual(['POST', 'DELETE']);
  });

  it('shows who reacted on your own photo, live, and no buttons', () => {
    open('c');
    const bar = screen.getByRole('group', { name: 'Reactions' });
    expect(within(bar).queryByRole('button')).not.toBeInTheDocument();
    expect(within(bar).getByText('No reactions yet')).toBeInTheDocument();
    act(() =>
      useQuests.setState({ reactions: [{ post_id: 'c', user_id: home.partner.id, emoji: '❤️' }] }),
    );
    expect(within(bar).getByLabelText('1 ❤️: Ben')).toBeInTheDocument();
  });

  it('cannot react offline', () => {
    useOnline.setState({ online: false });
    open('b');
    for (const button of within(screen.getByRole('group', { name: 'Reactions' })).getAllByRole(
      'button',
    ))
      expect(button).toBeDisabled();
  });
});

describe('touch gestures', () => {
  it('a single tap hides the controls and the next tap shows them again', async () => {
    open('b');
    const header = () => screen.getByText('2 / 3').closest('header')!;
    expect(header().className).toContain('opacity-100');
    tap(slide('Second'));
    await waitFor(() => expect(header().className).toContain('opacity-0'));
    tap(slide('Second'));
    await waitFor(() => expect(header().className).toContain('opacity-100'));
  });

  it('a double tap sends a heart, once, and never takes one back', async () => {
    const calls: string[] = [];
    mockHttp(({ method, url }) => {
      if (url.pathname.includes('/storage/v1/')) return jsonResponse([]);
      calls.push(method);
      return new Response(null, { status: 204 });
    });
    const { container } = open('b');
    tap(slide('Second'));
    tap(slide('Second'));
    expect(container.querySelector('.heart-pop')).not.toBeNull();
    await waitFor(() => expect(calls).toEqual(['POST']));
    // Already hearted: a second double tap shows the heart again but does not remove it.
    tap(slide('Second'));
    tap(slide('Second'));
    await new Promise((r) => setTimeout(r, 50));
    expect(calls).toEqual(['POST']);
    // The double tap did not also toggle the controls.
    await new Promise((r) => setTimeout(r, DOUBLE_TAP_MS + 50));
    expect(screen.getByText('2 / 3').closest('header')!.className).toContain('opacity-100');
  });

  it('a double tap on your own photo does nothing', async () => {
    const { container } = open('c');
    tap(slide('Mine'));
    tap(slide('Mine'));
    expect(container.querySelector('.heart-pop')).toBeNull();
  });

  it('dragging down far enough closes it, a short drag springs back', () => {
    open('b');
    const el = slide('Second');
    pointer(el, 'pointerDown', 1, 100, 100);
    pointer(el, 'pointerMove', 1, 102, 160);
    pointer(el, 'pointerUp', 1, 102, 160);
    expect(onClose).not.toHaveBeenCalled();
    pointer(el, 'pointerDown', 1, 100, 100);
    pointer(el, 'pointerMove', 1, 104, 160);
    pointer(el, 'pointerMove', 1, 104, 260);
    pointer(el, 'pointerUp', 1, 104, 260);
    expect(onClose).toHaveBeenCalledOnce();
  });

  it('a sideways drag is left to the browser (the swipe between photos) and never closes', () => {
    open('b');
    const el = slide('Second');
    pointer(el, 'pointerDown', 1, 100, 100);
    pointer(el, 'pointerMove', 1, 220, 110);
    pointer(el, 'pointerUp', 1, 220, 110);
    expect(onClose).not.toHaveBeenCalled();
  });

  it('pinching zooms in, and releasing a pinch that ended near 1x snaps back', async () => {
    open('b');
    const el = slide('Second');
    const inner = () => el.firstElementChild as HTMLElement;
    pointer(el, 'pointerDown', 1, 100, 100);
    pointer(el, 'pointerDown', 2, 200, 100);
    pointer(el, 'pointerMove', 2, 300, 100);
    expect(inner().style.transform).toContain('scale(2)');
    pointer(el, 'pointerUp', 2, 300, 100);
    pointer(el, 'pointerUp', 1, 100, 100);
    expect(screen.getByRole('button', { name: 'Zoom out' })).toBeInTheDocument();
    // While zoomed in the sideways swipe between photos is switched off.
    expect((el.parentElement as HTMLElement).style.overflowX).toBe('hidden');
    pointer(el, 'pointerDown', 1, 100, 100);
    pointer(el, 'pointerDown', 2, 300, 100);
    pointer(el, 'pointerMove', 2, 100.5, 100);
    pointer(el, 'pointerUp', 2, 100.5, 100);
    pointer(el, 'pointerUp', 1, 100, 100);
    expect(inner().style.transform).toContain('scale(1)');
  });

  it('the Zoom button zooms in and out for people without a touch screen', async () => {
    const user = userEvent.setup();
    open('b');
    const inner = () => slide('Second').firstElementChild as HTMLElement;
    await user.click(screen.getByRole('button', { name: 'Zoom in' }));
    expect(inner().style.transform).toContain('scale(2.5)');
    await user.click(screen.getByRole('button', { name: 'Zoom out' }));
    expect(inner().style.transform).toContain('scale(1)');
  });
});

describe('saving the photo to the phone', () => {
  const save = () => screen.getByRole('button', { name: 'Save photo' });
  const saver = () => vi.mocked(savePhotoLib.savePhoto);
  beforeEach(() => saver().mockReset());

  it('saves the full-size photo on screen, named for the day and the person', async () => {
    saver().mockResolvedValue('downloaded');
    const user = userEvent.setup();
    open('b');
    await user.click(save());
    await waitFor(() => expect(saver()).toHaveBeenCalledOnce());
    const [url, name] = saver().mock.calls[0];
    expect(url).toContain('g/b.jpg?token=test'); // the full photo, not the feed image
    expect(name).toBe('pocket-home-2026-10-31-ben.jpg');
    expect(feedback.toast).toHaveBeenCalledWith('Photo saved');
  });

  it('saves the photo you moved to, and your own photos too', async () => {
    saver().mockResolvedValue('shared');
    const user = userEvent.setup();
    open('c');
    await user.click(save());
    await waitFor(() => expect(saver()).toHaveBeenCalledOnce());
    expect(saver().mock.calls[0][0]).toContain('g/c.jpg');
    expect(String(saver().mock.calls[0][1])).toMatch(/-ada\.jpg$/);
  });

  it('is quiet when the share sheet was used or closed, and says so when it failed', async () => {
    const user = userEvent.setup();
    open('b');
    for (const outcome of ['shared', 'cancelled'] as const) {
      saver().mockResolvedValueOnce(outcome);
      await user.click(save());
      await waitFor(() => expect(saver()).toHaveBeenCalled());
    }
    expect(feedback.toast).not.toHaveBeenCalled();
    saver().mockResolvedValueOnce('failed');
    await user.click(save());
    await waitFor(() =>
      expect(feedback.toast).toHaveBeenCalledWith(
        "Couldn't save that photo. Try again in a moment.",
      ),
    );
  });

  it('cannot be tapped twice while saving', async () => {
    let finish: (outcome: 'downloaded') => void = () => undefined;
    saver().mockReturnValue(new Promise((resolve) => (finish = resolve)));
    const user = userEvent.setup();
    open('b');
    await user.click(save());
    await waitFor(() => expect(save()).toBeDisabled());
    expect(save()).toHaveTextContent('Saving...');
    await user.click(save());
    expect(saver()).toHaveBeenCalledOnce();
    await act(async () => finish('downloaded'));
    expect(save()).toBeEnabled();
  });

  it('is disabled offline, with the usual hint', () => {
    useOnline.setState({ online: false });
    open('b');
    expect(save()).toBeDisabled();
    expect(save()).toHaveAttribute('title', "You're offline");
    expect(saver()).not.toHaveBeenCalled();
  });
});
