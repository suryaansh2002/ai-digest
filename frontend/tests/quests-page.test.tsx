import { act, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { QuestsPage, REWARD_BURST_MS } from '../src/features/quests/QuestsPage';
import { useQuests } from '../src/data/quests';
import { useOnline } from '../src/lib/online';
import * as image from '../src/lib/image';
import { toast } from '../src/features/decorate/editStore';
import { makePost } from './fixtures/data';
import { componentHome } from './support/components';
import { apiError, deferred, jsonResponse, mockHttp } from './support/http';

let home: ReturnType<typeof componentHome>;
beforeEach(() => {
  home = componentHome();
  vi.stubGlobal(
    'URL',
    class extends URL {
      static createObjectURL = vi.fn((file: File) => `blob:test/${file.name}`);
      static revokeObjectURL = vi.fn();
    },
  );
  vi.spyOn(image, 'prepareQuestPhoto').mockResolvedValue({
    photo: new Blob(['photo']),
    feed: new Blob(['feed']),
    thumb: new Blob(['thumb']),
  });
});

async function choosePhoto(user: ReturnType<typeof userEvent.setup>, fileName = 'moment.jpg') {
  const picker = document.querySelector<HTMLInputElement>('input[type="file"]');
  if (!picker) throw new Error('Photo picker is missing');
  // Native file pickers are hidden and opened by the accessible Take photo button.
  await user.upload(picker, new File(['photo'], fileName, { type: 'image/jpeg' }));
  return picker;
}

function postResponses() {
  return mockHttp(({ url, method }) => {
    if (url.pathname.includes('/storage/v1/object/')) return jsonResponse({ Key: 'uploaded' });
    if (url.pathname.endsWith('/quest_posts') && method === 'POST')
      return jsonResponse(makePost(), 201);
    if (url.pathname.endsWith('/rooms')) return jsonResponse({ ...home.room, coins: 210 });
    throw new Error(`Unexpected photo request ${method} ${url}`);
  });
}

describe('daily photo component', () => {
  it("shows both people's progress and prevents opening the picker offline", async () => {
    const user = userEvent.setup();
    useQuests.setState({ posts: [makePost({ user_id: home.partner.id })] });
    useOnline.setState({ online: false });
    render(<QuestsPage />);
    expect(screen.getByText('You: waiting for you')).toBeInTheDocument();
    expect(screen.getByText('Ben: posted')).toBeInTheDocument();
    const take = screen.getByRole('button', { name: "You're offline" });
    expect(take).toBeDisabled();
    await user.click(take);
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(fetch).not.toHaveBeenCalled();
  });

  it('opens a preview, retains caption limits and revokes replaced/cancelled preview URLs', async () => {
    const user = userEvent.setup();
    const view = render(<QuestsPage />);
    await user.click(screen.getByRole('button', { name: 'Take photo' }));
    const picker = await choosePhoto(user);
    expect(picker).toHaveAttribute('accept', 'image/*');
    expect(picker).toHaveAttribute('capture', 'environment');
    expect(screen.getByRole('dialog', { name: 'Post your photo' })).toBeInTheDocument();
    expect(screen.getByRole('img', { name: 'Your photo' })).toHaveAttribute(
      'src',
      'blob:test/moment.jpg',
    );
    expect(screen.getByLabelText('Caption (optional)')).toHaveAttribute('maxlength', '200');
    await choosePhoto(user, 'replacement.jpg');
    expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:test/moment.jpg');
    await user.click(screen.getAllByRole('button', { name: 'Close' }).at(-1)!);
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:test/replacement.jpg');
    await choosePhoto(user, 'last.jpg');
    view.unmount();
    expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:test/last.jpg');
  });

  it.each([
    ['first photo', 0, false, 'Posted! +10 coins. +20 more when they post too.'],
    ['partner already posted', 0, true, 'Posted! +30 coins, and your streak grows.'],
    ['extra photo', 1, false, "Added! Extra photos don't earn coins."],
  ] as const)(
    'submits the %s and displays the appropriate reward message',
    async (_scenario, count, partnerPosted, expectedToast) => {
      const user = userEvent.setup();
      const posts = count ? [makePost({ id: 'previous' })] : [];
      if (partnerPosted) posts.push(makePost({ id: 'partner-post', user_id: home.partner.id }));
      useQuests.setState({ posts });
      const calls = postResponses();
      render(<QuestsPage />);
      await choosePhoto(user);
      await user.type(screen.getByLabelText('Caption (optional)'), '  A good day  ');
      await user.click(screen.getByRole('button', { name: 'Post' }));
      expect(
        await screen.findByText(count ? 'You: posted 2 photos' : 'You: posted'),
      ).toBeInTheDocument();
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
      expect(calls.find((call) => call.url.pathname.endsWith('/quest_posts'))?.body).toMatchObject({
        caption: 'A good day',
        user_id: home.profile.id,
        quest_date: '2026-10-31',
      });
      expect(toast).toHaveBeenCalledWith(expectedToast);
    },
  );

  it('keeps the selected photo and caption after failure and supports retry', async () => {
    const user = userEvent.setup();
    vi.mocked(image.prepareQuestPhoto).mockRejectedValueOnce(new Error('bad image'));
    render(<QuestsPage />);
    await choosePhoto(user);
    await user.type(screen.getByLabelText('Caption (optional)'), 'Keep this');
    await user.click(screen.getByRole('button', { name: 'Post' }));
    expect(await screen.findByRole('alert')).toHaveTextContent(
      "Couldn't read that photo. Try another one.",
    );
    expect(screen.getByLabelText('Caption (optional)')).toHaveValue('Keep this');
    expect(screen.getByRole('img', { name: 'Your photo' })).toBeInTheDocument();
    postResponses();
    await user.click(screen.getByRole('button', { name: 'Post' }));
    expect(await screen.findByText('You: posted')).toBeInTheDocument();
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('prevents repeated submission and dismissal while posting', async () => {
    const user = userEvent.setup();
    const pending = deferred<Awaited<ReturnType<typeof image.prepareQuestPhoto>>>();
    vi.mocked(image.prepareQuestPhoto).mockReturnValue(pending.promise);
    render(<QuestsPage />);
    await choosePhoto(user);
    await user.click(screen.getByRole('button', { name: 'Post' }));
    const posting = screen.getByRole('button', { name: 'Posting...' });
    expect(posting).toBeDisabled();
    await user.click(posting);
    for (const close of screen.getAllByRole('button', { name: 'Close' })) await user.click(close);
    expect(screen.getByRole('dialog')).toBeInTheDocument();
    expect(image.prepareQuestPhoto).toHaveBeenCalledTimes(1);
    postResponses();
    await act(async () =>
      pending.resolve({
        photo: new Blob(['photo']),
        feed: new Blob(['feed']),
        thumb: new Blob(['thumb']),
      }),
    );
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('disables posting if the connection drops after preview selection', async () => {
    const user = userEvent.setup();
    render(<QuestsPage />);
    await choosePhoto(user);
    act(() => useOnline.setState({ online: false }));
    const offline = within(screen.getByRole('dialog')).getByRole('button', {
      name: "You're offline",
    });
    expect(offline).toBeDisabled();
    await user.click(offline);
    expect(image.prepareQuestPhoto).not.toHaveBeenCalled();
    act(() => useOnline.setState({ online: true }));
    expect(within(screen.getByRole('dialog')).getByRole('button', { name: 'Post' })).toBeEnabled();
  });

  it("removes the picker at the daily limit while ignoring yesterday's photos", () => {
    useQuests.setState({
      posts: Array.from({ length: 5 }, (_, index) => makePost({ id: `post-${index}` })),
    });
    const view = render(<QuestsPage />);
    expect(screen.getByText(/That's 5 photos today/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /photo/i })).not.toBeInTheDocument();
    act(() => useQuests.setState({ posts: [makePost({ quest_date: '2026-10-30' })] }));
    view.rerender(<QuestsPage />);
    expect(screen.getByRole('button', { name: 'Take photo' })).toBeEnabled();
  });

  it('shows an actionable server rejection without dismissing the photo', async () => {
    const user = userEvent.setup();
    mockHttp(({ url, method }) =>
      url.pathname.endsWith('/quest_posts')
        ? apiError('daily photo limit reached', 400)
        : jsonResponse(method === 'DELETE' ? [] : { Key: 'uploaded' }),
    );
    render(<QuestsPage />);
    await choosePhoto(user);
    await user.click(screen.getByRole('button', { name: 'Post' }));
    expect(await screen.findByRole('alert')).toHaveTextContent("That's the limit: 5 photos a day.");
    expect(screen.getByRole('dialog')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Post' })).toBeEnabled();
  });
});

describe('choosing the photo and the reward moment', () => {
  const pickFrom = (testId: string | null) =>
    testId
      ? screen.getByTestId(testId)
      : (document.querySelector('input[type="file"][capture]') as HTMLInputElement);

  it('offers the camera and the photo library as separate choices', async () => {
    const user = userEvent.setup();
    render(<QuestsPage />);
    expect(screen.getByRole('button', { name: 'Take photo' })).toBeEnabled();
    expect(screen.getByRole('button', { name: 'Choose from library' })).toBeEnabled();
    const camera = pickFrom(null);
    const library = pickFrom('library-input');
    expect(camera).toHaveAttribute('capture', 'environment');
    expect(library).not.toHaveAttribute('capture'); // no forced camera: an existing photo can be picked
    const clicked = vi.spyOn(library, 'click');
    await user.click(screen.getByRole('button', { name: 'Choose from library' }));
    expect(clicked).toHaveBeenCalledOnce();
    await user.upload(library, new File(['photo'], 'from-library.jpg', { type: 'image/jpeg' }));
    expect(screen.getByRole('dialog', { name: 'Post your photo' })).toBeInTheDocument();
  });

  it('lets you retake or pick another photo from inside the composer', async () => {
    const user = userEvent.setup();
    render(<QuestsPage />);
    await choosePhoto(user);
    const camera = pickFrom(null);
    const library = pickFrom('library-input');
    const cameraClick = vi.spyOn(camera, 'click');
    const libraryClick = vi.spyOn(library, 'click');
    await user.click(screen.getByRole('button', { name: 'Retake' }));
    await user.click(screen.getByRole('button', { name: 'Choose another' }));
    expect(cameraClick).toHaveBeenCalledOnce();
    expect(libraryClick).toHaveBeenCalledOnce();
  });

  it.each([
    ['first photo', [], '+10 🪙'],
    ['partner already posted', 'partner', '+30 🪙'],
  ] as const)(
    'shows the coins you earned for the %s, then removes them',
    async (_name, who, text) => {
      const user = userEvent.setup();
      useQuests.setState({
        posts: who === 'partner' ? [makePost({ id: 'p', user_id: home.partner.id })] : [],
      });
      postResponses();
      render(<QuestsPage />);
      await choosePhoto(user);
      await user.click(screen.getByRole('button', { name: 'Post' }));
      expect(await screen.findByText(text)).toBeInTheDocument();
      await waitFor(() => expect(screen.queryByText(text)).not.toBeInTheDocument(), {
        timeout: REWARD_BURST_MS + 1500,
      });
    },
  );

  it('does not celebrate coins for an extra photo', async () => {
    const user = userEvent.setup();
    useQuests.setState({ posts: [makePost({ id: 'previous' })] });
    postResponses();
    render(<QuestsPage />);
    await choosePhoto(user);
    await user.click(screen.getByRole('button', { name: 'Post' }));
    await screen.findByText('You: posted 2 photos');
    expect(screen.queryByText(/🪙/)).not.toBeInTheDocument();
  });

  it('keeps the composer open with the reason when the post is refused', async () => {
    const user = userEvent.setup();
    mockHttp(({ url }) =>
      url.pathname.includes('/storage/v1/object/') ? apiError('refused') : jsonResponse({}),
    );
    render(<QuestsPage />);
    await choosePhoto(user);
    await user.type(screen.getByLabelText('Caption (optional)'), 'still here');
    await user.click(screen.getByRole('button', { name: 'Post' }));
    expect(await screen.findByRole('alert')).toHaveTextContent("Couldn't upload the photo");
    expect(screen.getByLabelText('Caption (optional)')).toHaveValue('still here');
    expect(screen.getByRole('dialog', { name: 'Post your photo' })).toBeInTheDocument();
  });
});
