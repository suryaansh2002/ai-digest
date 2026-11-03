import { act, fireEvent, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { PostCard } from '../src/features/quests/PostCard';
import { EMOJIS, useQuests } from '../src/data/quests';
import { useOnline } from '../src/lib/online';
import { makePost } from './fixtures/data';
import { componentHome } from './support/components';
import { apiError, deferred, mockHttp } from './support/http';

let home: ReturnType<typeof componentHome>;
const onOpen = vi.fn();
const card = (
  post: ReturnType<typeof makePost>,
  extra: { imageUrl?: string; thumbUrl?: string } = {},
) => <PostCard post={post} onOpen={onOpen} {...extra} />;
const partnerPost = () => makePost({ user_id: home.partner.id });
const openTray = (user: ReturnType<typeof userEvent.setup>) =>
  user.click(screen.getByRole('button', { name: 'React' }));

beforeEach(() => {
  home = componentHome();
  onOpen.mockClear();
});

describe('photo card interactions', () => {
  it('shows partner details, caption and image alternative text', () => {
    render(
      card(makePost({ user_id: home.partner.id, caption: 'A sunset' }), {
        thumbUrl: 'https://images.example.test/thumb.jpg',
      }),
    );
    expect(screen.getByRole('article', { name: "Ben's post" })).toBeInTheDocument();
    expect(screen.getByRole('img', { name: 'A sunset' })).toHaveAttribute(
      'src',
      'https://images.example.test/thumb.jpg',
    );
    expect(screen.getByText('A sunset')).toBeInTheDocument();
  });

  it('asks the Feed to open the photo in the gallery', async () => {
    const user = userEvent.setup();
    render(card(makePost()));
    await user.click(screen.getByRole('button', { name: 'Open photo' }));
    expect(onOpen).toHaveBeenCalledOnce();
  });

  it('shows the blurred thumbnail behind the sharp image until it has loaded', () => {
    const view = render(
      card(makePost(), {
        imageUrl: 'https://images.example.test/feed.jpg',
        thumbUrl: 'https://images.example.test/thumb.jpg',
      }),
    );
    const placeholder = () => view.container.querySelector('img[aria-hidden]');
    expect(placeholder()).toHaveAttribute('src', 'https://images.example.test/thumb.jpg');
    fireEvent.load(screen.getByRole('img'));
    expect(placeholder()).toBeNull();
    expect(screen.getByRole('img')).toHaveAttribute('src', 'https://images.example.test/feed.jpg');
  });

  it('shows received counts on your own post without any reaction buttons', () => {
    useQuests.setState({
      reactions: [{ post_id: 'post-1', user_id: home.partner.id, emoji: '🔥' }],
    });
    render(card(makePost()));
    const reactions = screen.getByRole('group', { name: 'Reactions' });
    expect(within(reactions).queryByRole('button')).not.toBeInTheDocument();
    expect(within(reactions).getByLabelText('1 🔥')).toBeInTheDocument();
  });
});

describe('reacting from the card', () => {
  it('is calm by default: a summary of what was given and one React button', () => {
    useQuests.setState({
      reactions: [{ post_id: 'post-1', user_id: home.profile.id, emoji: '❤️' }],
    });
    render(card(partnerPost()));
    const reactions = screen.getByRole('group', { name: 'Reactions' });
    expect(within(reactions).getAllByRole('button')).toHaveLength(1);
    expect(within(reactions).getByLabelText('1 ❤️')).toBeInTheDocument();
  });

  it('opens a tray of five, reacts, closes the tray and shows your reaction in the summary', async () => {
    const user = userEvent.setup();
    const calls = mockHttp(() => new Response(null, { status: 204 }));
    render(card(partnerPost()));
    expect(screen.queryByRole('button', { name: 'React 🔥' })).not.toBeInTheDocument();
    await openTray(user);
    for (const emoji of EMOJIS)
      expect(screen.getByRole('button', { name: `React ${emoji}` })).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'React 🔥' }));
    expect(calls.map((c) => c.method)).toEqual(['POST']);
    expect(screen.queryByRole('button', { name: 'React 🔥' })).not.toBeInTheDocument(); // tray closed
    expect(screen.getByLabelText('1 🔥')).toBeInTheDocument();
    expect(screen.getByText('Change')).toBeInTheDocument();
  });

  it('removes your reaction when you tap the same one again', async () => {
    const user = userEvent.setup();
    const calls = mockHttp(() => new Response(null, { status: 204 }));
    useQuests.setState({
      reactions: [{ post_id: 'post-1', user_id: home.profile.id, emoji: '🔥' }],
    });
    render(card(partnerPost()));
    await openTray(user);
    expect(screen.getByRole('button', { name: 'React 🔥' })).toHaveAttribute(
      'aria-pressed',
      'true',
    );
    await user.click(screen.getByRole('button', { name: 'React 🔥' }));
    expect(calls.map((c) => c.method)).toEqual(['DELETE']);
    expect(screen.queryByLabelText('1 🔥')).not.toBeInTheDocument();
  });

  it('puts the previous reaction back when a change is refused', async () => {
    const user = userEvent.setup();
    const pending = deferred<Response>();
    mockHttp(() => pending.promise);
    useQuests.setState({
      reactions: [{ post_id: 'post-1', user_id: home.profile.id, emoji: '🔥' }],
    });
    render(card(partnerPost()));
    await openTray(user);
    await user.click(screen.getByRole('button', { name: 'React 😂' }));
    expect(screen.getByLabelText('1 😂')).toBeInTheDocument(); // shown at once
    await act(async () => pending.resolve(apiError()));
    expect(screen.getByLabelText('1 🔥')).toBeInTheDocument();
    expect(screen.queryByLabelText('1 😂')).not.toBeInTheDocument();
  });

  it('disables reacting offline and recovers on reconnect', async () => {
    const user = userEvent.setup();
    useOnline.setState({ online: false });
    render(card(partnerPost()));
    const react = screen.getByRole('button', { name: 'React' });
    expect(react).toBeDisabled();
    await user.click(react);
    expect(fetch).not.toHaveBeenCalled();
    act(() => useOnline.setState({ online: true }));
    expect(screen.getByRole('button', { name: 'React' })).toBeEnabled();
  });
});

describe('image loading', () => {
  it('replaces failed thumbnails with a readable fallback', () => {
    render(card(makePost(), { thumbUrl: 'https://images.example.test/broken.jpg' }));
    fireEvent.error(screen.getByRole('img'));
    expect(screen.getByText('Photo unavailable right now')).toBeInTheDocument();
    expect(screen.queryByRole('img')).not.toBeInTheDocument();
  });

  it('[REG-012] recovers a failed thumbnail when a fresh signed URL arrives', () => {
    const post = makePost();
    const view = render(card(post, { thumbUrl: 'https://images.example.test/expired.jpg' }));
    fireEvent.error(screen.getByRole('img'));
    view.rerender(card(post, { thumbUrl: 'https://images.example.test/renewed.jpg' }));
    expect(screen.getByRole('img')).toHaveAttribute(
      'src',
      'https://images.example.test/renewed.jpg',
    );
    expect(screen.queryByText('Photo unavailable right now')).not.toBeInTheDocument();
  });
});
