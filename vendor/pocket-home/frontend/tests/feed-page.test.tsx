import { act, render, screen } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { FeedPage } from '../src/features/quests/FeedPage';
import { useQuests } from '../src/data/quests';
import { makePost } from './fixtures/data';
import { componentHome } from './support/components';
import { jsonResponse, mockHttp } from './support/http';

const flags = vi.hoisted(() => ({ reveal: false }));
vi.mock('../src/lib/flags', () => ({
  get REVEAL_AFTER_POSTING() {
    return flags.reveal;
  },
}));

let home: ReturnType<typeof componentHome>;
beforeEach(() => {
  home = componentHome();
  flags.reveal = false;
  mockHttp(({ body }) => {
    const { paths } = body as { paths: string[] };
    return jsonResponse(
      paths.map((path) => ({ path, signedURL: `/object/sign/${path}?token=test` })),
    );
  });
});

describe('feed rendering and reveal rules', () => {
  it('distinguishes loading from a loaded empty feed', () => {
    render(<FeedPage />);
    expect(screen.getByText('Loading...')).toBeInTheDocument();
    expect(screen.queryByText(/No photos yet/)).not.toBeInTheDocument();
    act(() => useQuests.setState({ loaded: true }));
    expect(screen.queryByText('Loading...')).not.toBeInTheDocument();
    expect(screen.getByText("No photos yet. Today's quest is waiting.")).toBeInTheDocument();
  });

  it('groups newest-first photos into today and yesterday and shows the feed image, or the full photo for older posts', async () => {
    const posts = [
      makePost({
        id: 'today',
        photo_path: 'feed/today.jpg',
        feed_path: 'feed/today-feed.jpg',
        thumb_path: 'feed/today-thumb.jpg',
      }),
      makePost({
        id: 'yesterday',
        quest_date: '2026-10-30',
        photo_path: 'feed/yesterday.jpg',
        feed_path: null,
        thumb_path: null,
      }),
    ];
    useQuests.setState({ posts, loaded: true });
    render(<FeedPage />);
    expect(
      screen.getAllByRole('heading', { level: 2 }).map((heading) => heading.textContent),
    ).toEqual(['Today', 'Yesterday']);
    const images = await screen.findAllByRole('img');
    expect(images.map((image) => image.getAttribute('src'))).toEqual([
      expect.stringContaining('/feed/today-feed.jpg?token=test'),
      expect.stringContaining('/feed/yesterday.jpg?token=test'),
    ]);
    // The small thumbnail sits blurred behind the sharp image until that has loaded.
    const placeholder = document.querySelector('img[aria-hidden]');
    expect(placeholder?.getAttribute('src')).toContain('/feed/today-thumb.jpg?token=test');
  });

  it('shows partner photos before posting when the reveal feature is disabled', async () => {
    useQuests.setState({
      posts: [makePost({ user_id: home.partner.id, thumb_path: 'feed/visible.jpg' })],
      loaded: true,
    });
    render(<FeedPage />);
    expect(screen.getByRole('article', { name: "Ben's post" })).toBeInTheDocument();
    await screen.findByRole('img');
  });

  it('does not render or request a hidden partner photo until you post today', async () => {
    flags.reveal = true;
    useQuests.setState({
      posts: [makePost({ id: 'partner', user_id: home.partner.id, thumb_path: 'feed/hidden.jpg' })],
      loaded: true,
    });
    render(<FeedPage />);
    expect(screen.queryByRole('article')).not.toBeInTheDocument();
    expect(fetch).not.toHaveBeenCalled();
    act(() =>
      useQuests.setState((state) => ({
        posts: [makePost({ id: 'mine', thumb_path: 'feed/mine.jpg' }), ...state.posts],
      })),
    );
    expect(screen.getByRole('article', { name: "Ben's post" })).toBeInTheDocument();
    expect(await screen.findAllByRole('img')).toHaveLength(2);
  });

  it("does not let yesterday's own post unlock today's partner photo", async () => {
    flags.reveal = true;
    useQuests.setState({
      posts: [
        makePost({ id: 'partner', user_id: home.partner.id, thumb_path: 'feed/still-hidden.jpg' }),
        makePost({ id: 'old', quest_date: '2026-10-30', thumb_path: 'feed/old-mine.jpg' }),
      ],
      loaded: true,
    });
    render(<FeedPage />);
    expect(screen.queryByRole('article', { name: "Ben's post" })).not.toBeInTheDocument();
    await screen.findByRole('img');
    const request = vi.mocked(fetch).mock.calls[0][1];
    expect(JSON.parse(String(request?.body)).paths).toEqual(['feed/old-mine.jpg']);
  });
});

describe('the locked photo card', () => {
  const partnerToday = () => makePost({ id: 'theirs', user_id: home.partner.id });
  const myToday = () => makePost({ id: 'mine', user_id: home.profile.id });

  it('explains that a partner photo is waiting instead of saying there are no photos', () => {
    flags.reveal = true;
    useQuests.setState({ posts: [partnerToday()], loaded: true });
    render(<FeedPage />);
    expect(screen.queryByText(/No photos yet/)).not.toBeInTheDocument();
    const card = screen.getByRole('region', { name: 'Photo waiting for you' });
    expect(card).toHaveTextContent("Ben posted today's photo");
    expect(card).toHaveTextContent('Post yours to see it.');
    expect(screen.queryByRole('article')).not.toBeInTheDocument(); // the photo itself stays hidden
  });

  it('takes you to the Quests tab to post', async () => {
    flags.reveal = true;
    const seen: unknown[] = [];
    const listener = (e: Event) => seen.push((e as CustomEvent).detail);
    window.addEventListener('pocket:open-tab', listener);
    useQuests.setState({ posts: [partnerToday()], loaded: true });
    render(<FeedPage />);
    screen.getByRole('button', { name: 'Take your photo' }).click();
    window.removeEventListener('pocket:open-tab', listener);
    expect(seen).toEqual(['quests']);
  });

  it('goes away, and the photo shows, once you have posted', () => {
    flags.reveal = true;
    useQuests.setState({ posts: [partnerToday(), myToday()], loaded: true });
    render(<FeedPage />);
    expect(screen.queryByRole('region', { name: 'Photo waiting for you' })).not.toBeInTheDocument();
    expect(screen.getAllByRole('article')).toHaveLength(2);
  });

  it('does not appear when the reveal rule is off, when the partner has not posted, or for yesterday', () => {
    flags.reveal = false;
    useQuests.setState({ posts: [partnerToday()], loaded: true });
    const view = render(<FeedPage />);
    expect(screen.queryByRole('region', { name: 'Photo waiting for you' })).not.toBeInTheDocument();
    view.unmount();
    flags.reveal = true;
    useQuests.setState({ posts: [], loaded: true });
    const empty = render(<FeedPage />);
    expect(screen.queryByRole('region', { name: 'Photo waiting for you' })).not.toBeInTheDocument();
    expect(screen.getByText("No photos yet. Today's quest is waiting.")).toBeInTheDocument();
    empty.unmount();
    useQuests.setState({ posts: [{ ...partnerToday(), quest_date: '2026-10-30' }], loaded: true });
    render(<FeedPage />);
    expect(screen.queryByRole('region', { name: 'Photo waiting for you' })).not.toBeInTheDocument();
  });
});
