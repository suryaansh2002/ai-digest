import { act, fireEvent, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { Composer, COUNTER_FROM, type ComposerProps } from '../src/features/quests/Composer';
import type { PostStage } from '../src/data/quests';
import { deferred } from './support/http';

beforeEach(() => {
  vi.stubGlobal(
    'URL',
    class extends URL {
      static createObjectURL = vi.fn(() => 'blob:test/photo');
      static revokeObjectURL = vi.fn();
    },
  );
});

function setup(over: Partial<ComposerProps> = {}) {
  const props: ComposerProps = {
    file: new File(['photo'], 'moment.jpg', { type: 'image/jpeg' }),
    online: true,
    onSubmit: vi.fn(async () => null),
    onClose: vi.fn(),
    onRetake: vi.fn(),
    onChooseAnother: vi.fn(),
    ...over,
  };
  render(<Composer {...props} />);
  return props;
}
const caption = () => screen.getByPlaceholderText('Say something (optional)');

describe('the composer screen', () => {
  it('shows the photo large, a caption field of at least 16px, and Post', () => {
    setup();
    expect(screen.getByRole('dialog', { name: 'Post your photo' })).toBeInTheDocument();
    expect(screen.getByAltText('Your photo')).toHaveAttribute('src', 'blob:test/photo');
    expect(caption().className).toContain('text-base'); // 16px, so iPhone doesn't zoom
    expect(screen.getByRole('button', { name: 'Post' })).toBeEnabled();
  });

  it('sends the caption and shows each stage of progress, then leaves closing to the parent', async () => {
    const user = userEvent.setup();
    const pending = deferred<string | null>();
    let report!: (stage: PostStage) => void;
    const onSubmit = vi.fn((_c: string, onProgress: (s: PostStage) => void) => {
      report = onProgress;
      return pending.promise;
    });
    setup({ onSubmit });
    await user.type(caption(), 'A moment');
    await user.click(screen.getByRole('button', { name: 'Post' }));
    expect(onSubmit.mock.calls[0][0]).toBe('A moment');
    expect(screen.getByRole('progressbar')).toHaveAttribute('aria-valuenow', '25');
    expect(screen.getByText('Preparing your photo...')).toBeInTheDocument();
    act(() => report('uploading'));
    expect(screen.getByRole('progressbar')).toHaveAttribute('aria-valuenow', '65');
    act(() => report('saving'));
    expect(screen.getByText('Saving...')).toBeInTheDocument();
    // Busy: nothing can be changed or dismissed.
    expect(screen.getByRole('button', { name: 'Posting...' })).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Close' })).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Retake' })).toBeDisabled();
    expect(caption()).toBeDisabled();
    await act(async () => pending.resolve(null));
  });

  it('keeps the photo and the caption, and says why, when posting fails', async () => {
    const user = userEvent.setup();
    const onSubmit = vi.fn(
      async () => "Couldn't upload the photo. Check your connection and try again.",
    );
    const props = setup({ onSubmit });
    await user.type(caption(), 'Keep me');
    await user.click(screen.getByRole('button', { name: 'Post' }));
    expect(await screen.findByRole('alert')).toHaveTextContent("Couldn't upload the photo");
    expect(caption()).toHaveValue('Keep me');
    expect(screen.getByAltText('Your photo')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Post' })).toBeEnabled(); // retry
    expect(props.onClose).not.toHaveBeenCalled();
  });

  it('posts when Enter is pressed in the caption, once', async () => {
    const user = userEvent.setup();
    const props = setup();
    await user.type(caption(), 'Hi{Enter}');
    expect(props.onSubmit).toHaveBeenCalledOnce();
    expect(vi.mocked(props.onSubmit).mock.calls[0][0]).toBe('Hi');
  });

  it('does nothing on Enter while composing text with an input method', () => {
    const props = setup();
    fireEvent.keyDown(caption(), { key: 'Enter', isComposing: true });
    expect(props.onSubmit).not.toHaveBeenCalled();
  });

  it('cannot post offline and says so', async () => {
    const user = userEvent.setup();
    const props = setup({ online: false });
    const post = screen.getByRole('button', { name: "You're offline" });
    expect(post).toBeDisabled();
    await user.click(post);
    await user.type(caption(), '{Enter}');
    expect(props.onSubmit).not.toHaveBeenCalled();
  });

  it('shows the character counter only near the limit', async () => {
    setup();
    expect(screen.queryByText(/\/ 200/)).not.toBeInTheDocument();
    fireEvent.change(caption(), { target: { value: 'x'.repeat(COUNTER_FROM) } });
    expect(screen.getByText(`${COUNTER_FROM} / 200`)).toBeInTheDocument();
  });
});

describe('leaving the composer', () => {
  it('closes at once when there is no caption', async () => {
    const user = userEvent.setup();
    const props = setup();
    await user.click(screen.getByRole('button', { name: 'Close' }));
    expect(props.onClose).toHaveBeenCalledOnce();
  });

  it('asks before throwing away a caption, and lets you keep editing', async () => {
    const user = userEvent.setup();
    const props = setup();
    await user.type(caption(), 'Words I wrote');
    await user.click(screen.getByRole('button', { name: 'Close' }));
    expect(props.onClose).not.toHaveBeenCalled();
    expect(screen.getByRole('alertdialog', { name: 'Discard this post?' })).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Keep editing' }));
    expect(caption()).toHaveValue('Words I wrote');
    await user.click(screen.getByRole('button', { name: 'Close' }));
    await user.click(screen.getByRole('button', { name: 'Discard' }));
    expect(props.onClose).toHaveBeenCalledOnce();
  });

  it('offers retaking and choosing another photo', async () => {
    const user = userEvent.setup();
    const props = setup();
    await user.click(screen.getByRole('button', { name: 'Retake' }));
    await user.click(screen.getByRole('button', { name: 'Choose another' }));
    expect(props.onRetake).toHaveBeenCalledOnce();
    expect(props.onChooseAnother).toHaveBeenCalledOnce();
  });
});

describe('following the visible area (iPhone keyboard)', () => {
  it('sizes the screen to the visual viewport so Post stays above the keyboard', () => {
    const listeners: Record<string, () => void> = {};
    const vv = {
      height: 780,
      offsetTop: 0,
      addEventListener: (type: string, fn: () => void) => (listeners[type] = fn),
      removeEventListener: () => undefined,
    };
    Object.defineProperty(window, 'visualViewport', { configurable: true, value: vv });
    setup();
    const dialog = screen.getByRole('dialog');
    expect(dialog).toHaveStyle({ height: '780px', top: '0px' });
    act(() => {
      vv.height = 420; // the keyboard opened
      vv.offsetTop = 0;
      listeners.resize();
    });
    expect(dialog).toHaveStyle({ height: '420px' });
    Reflect.deleteProperty(window, 'visualViewport');
  });
});
