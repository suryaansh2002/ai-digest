import { act, fireEvent, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it } from 'vitest';
import { PostCard } from '../src/features/quests/PostCard';
import { useQuests } from '../src/data/quests';
import { useOnline } from '../src/lib/online';
import { makePost } from './fixtures/data';
import { componentHome } from './support/components';
import { apiError, deferred, jsonResponse, mockHttp } from './support/http';

let home: ReturnType<typeof componentHome>;
beforeEach(() => {
  home = componentHome();
});

describe('photo card interactions', () => {
  it('shows partner details, caption and image alternative text', () => {
    render(
      <PostCard
        post={makePost({ user_id: home.partner.id, caption: 'A sunset' })}
        thumbUrl="https://images.example.test/thumb.jpg"
      />,
    );
    expect(screen.getByRole('article', { name: "Ben's post" })).toBeInTheDocument();
    expect(screen.getByRole('img', { name: 'A sunset' })).toHaveAttribute(
      'src',
      'https://images.example.test/thumb.jpg',
    );
    expect(screen.getByText('A sunset')).toBeInTheDocument();
  });

  it('shows received counts on your own post without reaction buttons', () => {
    useQuests.setState({
      reactions: [{ post_id: 'post-1', user_id: home.partner.id, emoji: '🔥' }],
    });
    render(<PostCard post={makePost()} />);
    const reactions = screen.getByRole('group', { name: 'Reactions' });
    expect(within(reactions).queryByRole('button')).not.toBeInTheDocument();
    expect(within(reactions).getByLabelText('1 🔥')).toBeInTheDocument();
  });

  it('optimistically marks a reaction pressed and removes it on a second tap', async () => {
    const user = userEvent.setup();
    const calls = mockHttp(() => new Response(null, { status: 204 }));
    render(<PostCard post={makePost({ user_id: home.partner.id })} />);
    await user.click(screen.getByRole('button', { name: 'React 🔥' }));
    expect(screen.getByRole('button', { name: 'React 🔥' })).toHaveAttribute(
      'aria-pressed',
      'true',
    );
    await user.click(screen.getByRole('button', { name: 'React 🔥' }));
    expect(screen.getByRole('button', { name: 'React 🔥' })).toHaveAttribute(
      'aria-pressed',
      'false',
    );
    expect(calls.map((call) => call.method)).toEqual(['POST', 'DELETE']);
  });

  it('restores the previous pressed emoji when a change is refused', async () => {
    const user = userEvent.setup();
    const pending = deferred<Response>();
    mockHttp(() => pending.promise);
    useQuests.setState({
      reactions: [{ post_id: 'post-1', user_id: home.profile.id, emoji: '🔥' }],
    });
    render(<PostCard post={makePost({ user_id: home.partner.id })} />);
    await user.click(screen.getByRole('button', { name: 'React 😂' }));
    expect(screen.getByRole('button', { name: 'React 😂' })).toHaveAttribute(
      'aria-pressed',
      'true',
    );
    await act(async () => pending.resolve(apiError()));
    expect(screen.getByRole('button', { name: 'React 🔥' })).toHaveAttribute(
      'aria-pressed',
      'true',
    );
    expect(screen.getByRole('button', { name: 'React 😂' })).toHaveAttribute(
      'aria-pressed',
      'false',
    );
  });

  it('disables every reaction offline and recovers on reconnect', async () => {
    const user = userEvent.setup();
    useOnline.setState({ online: false });
    render(<PostCard post={makePost({ user_id: home.partner.id })} />);
    for (const button of within(screen.getByRole('group', { name: 'Reactions' })).getAllByRole(
      'button',
    ))
      expect(button).toBeDisabled();
    await user.click(screen.getByRole('button', { name: 'React 🔥' }));
    expect(fetch).not.toHaveBeenCalled();
    act(() => useOnline.setState({ online: true }));
    expect(screen.getByRole('button', { name: 'React 🔥' })).toBeEnabled();
  });

  it('replaces failed thumbnails with a readable fallback', () => {
    render(<PostCard post={makePost()} thumbUrl="https://images.example.test/broken.jpg" />);
    fireEvent.error(screen.getByRole('img'));
    expect(screen.getByText('Photo unavailable right now')).toBeInTheDocument();
    expect(screen.queryByRole('img')).not.toBeInTheDocument();
  });

  it('[REG-012] recovers a failed thumbnail when a fresh signed URL arrives', () => {
    const post = makePost();
    const view = render(
      <PostCard post={post} thumbUrl="https://images.example.test/expired.jpg" />,
    );
    fireEvent.error(screen.getByRole('img'));
    view.rerender(<PostCard post={post} thumbUrl="https://images.example.test/renewed.jpg" />);
    expect(screen.getByRole('img')).toHaveAttribute(
      'src',
      'https://images.example.test/renewed.jpg',
    );
    expect(screen.queryByText('Photo unavailable right now')).not.toBeInTheDocument();
  });

  it('opens the full-resolution photo and supports keyboard and button dismissal', async () => {
    const user = userEvent.setup();
    const post = makePost({ photo_path: 'viewer/post-card-full.jpg', caption: 'A moment' });
    const calls = mockHttp(() =>
      jsonResponse([{ path: post.photo_path, signedURL: '/object/sign/full.jpg?token=test' }]),
    );
    render(<PostCard post={post} />);
    await user.click(screen.getByRole('button', { name: 'Open photo' }));
    const dialog = screen.getByRole('dialog', { name: 'Photo' });
    expect(await within(dialog).findByRole('img', { name: 'A moment' })).toHaveAttribute(
      'src',
      expect.stringContaining('/object/sign/full.jpg?token=test'),
    );
    expect(calls[0].body).toEqual({ paths: [post.photo_path], expiresIn: 3600 });
    await user.keyboard('{Escape}');
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Open photo' }));
    await user.click(screen.getByRole('button', { name: 'Close' }));
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });
});
