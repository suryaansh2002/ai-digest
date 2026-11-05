import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { AudioBuffers, BUFFER_LIMITS } from '../src/lib/audioBuffers';
import { AUDIO_CLIPS } from '../src/lib/audioClips';
import { AudioContextFake, audioBuffer } from './support/audio';

let buffers: AudioBuffers;
let context: AudioContextFake;
let clock: number;
const settle = async () => {
  for (let i = 0; i < 12; i++) await Promise.resolve();
};
beforeEach(() => {
  clock = 0;
  context = new AudioContextFake();
  buffers = new AudioBuffers(() => clock);
  vi.stubGlobal(
    'fetch',
    vi.fn(async () => new Response(new Uint8Array(4))),
  );
});
afterEach(() => buffers.clear());

describe('short decoded audio cache', () => {
  it('shares one request, caches valid mono audio, and never invokes playback after decoding', async () => {
    buffers.prepare('pop-bubble', context.asContext());
    buffers.prepare('pop-bubble', context.asContext());
    await settle();
    expect(fetch).toHaveBeenCalledOnce();
    expect(context.decodeAudioData).toHaveBeenCalledOnce();
    expect(buffers.get('pop-bubble')).toBeDefined();
    expect(context.createBufferSource).not.toHaveBeenCalled();
    buffers.prepare('pop-bubble', context.asContext());
    expect(fetch).toHaveBeenCalledOnce();
  });
  it('bounds in-flight requests even when an aborted decoder has not settled', async () => {
    const finish: ((value: AudioBuffer) => void)[] = [];
    context.decodeAudioData.mockImplementation(
      () =>
        new Promise((resolve) => {
          finish.push(resolve);
        }),
    );
    buffers.prepare('pop-bubble', context.asContext());
    await settle();
    buffers.prepare('place-wood', context.asContext());
    await settle();
    buffers.cancel();
    buffers.prepare('coin-sparkle', context.asContext());
    expect(fetch).toHaveBeenCalledTimes(BUFFER_LIMITS.pending);
    expect(buffers.stats().pending).toBe(2);
    for (const resolve of finish) resolve(audioBuffer());
    await settle();
    expect(buffers.stats().pending).toBe(0);
    expect(buffers.get('place-wood')).toBeUndefined();
  });
  it('aborts and clears its timeout on cancellation and discards a late response', async () => {
    vi.useFakeTimers();
    let finish!: (value: Response) => void;
    vi.mocked(fetch).mockImplementation(
      () =>
        new Promise((resolve) => {
          finish = resolve;
        }),
    );
    buffers.prepare('pop-bubble', context.asContext());
    const signal = vi.mocked(fetch).mock.calls[0][1]!.signal!;
    expect(vi.getTimerCount()).toBe(1);
    buffers.cancel();
    expect(signal.aborted).toBe(true);
    expect(vi.getTimerCount()).toBe(0);
    finish(new Response(new Uint8Array(4)));
    await settle();
    expect(context.decodeAudioData).not.toHaveBeenCalled();
    expect(buffers.stats().pending).toBe(0);
  });
  it('times out a hanging request without queuing playback', async () => {
    vi.useFakeTimers();
    vi.mocked(fetch).mockImplementation(() => new Promise(() => {}));
    buffers.prepare('pop-bubble', context.asContext());
    const signal = vi.mocked(fetch).mock.calls[0][1]!.signal!;
    await vi.advanceTimersByTimeAsync(3000);
    expect(signal.aborted).toBe(true);
    expect(context.createBufferSource).not.toHaveBeenCalled();
  });
  it.each([
    'missing',
    'decode',
    'oversize',
    'duration',
    'stereo',
    'silent',
    'clipped',
    'nonfinite',
  ])('contains %s audio and retries only after the failure cooldown', async (kind) => {
    if (kind === 'missing') vi.mocked(fetch).mockResolvedValue(new Response('', { status: 404 }));
    if (kind === 'decode') context.decodeAudioData.mockRejectedValue(Error('bad WAV'));
    if (kind === 'oversize')
      vi.mocked(fetch).mockImplementation(
        async () => new Response(new Uint8Array(BUFFER_LIMITS.fileBytes + 1)),
      );
    if (kind === 'duration') context.decodeAudioData.mockResolvedValue(audioBuffer(3));
    if (kind === 'stereo') context.decodeAudioData.mockResolvedValue(audioBuffer(0.2, 2));
    if (kind === 'silent') context.decodeAudioData.mockResolvedValue(audioBuffer(0.2, 1, 0));
    if (kind === 'clipped') context.decodeAudioData.mockResolvedValue(audioBuffer(0.2, 1, 1));
    if (kind === 'nonfinite') context.decodeAudioData.mockResolvedValue(audioBuffer(0.2, 1, NaN));
    buffers.prepare('pop-bubble', context.asContext());
    await settle();
    expect(buffers.get('pop-bubble')).toBeUndefined();
    buffers.prepare('pop-bubble', context.asContext());
    expect(fetch).toHaveBeenCalledOnce();
    clock = 60_001;
    buffers.prepare('pop-bubble', context.asContext());
    await settle();
    expect(fetch).toHaveBeenCalledTimes(2);
  });
  it('evicts least-recently-used buffers within the decoded-byte budget', async () => {
    context.decodeAudioData.mockImplementation(async () => audioBuffer(2));
    for (const clip of AUDIO_CLIPS.slice(0, 9)) {
      buffers.prepare(clip, context.asContext());
      await settle();
      expect(buffers.stats().bytes).toBeLessThanOrEqual(BUFFER_LIMITS.bytes);
    }
    expect(buffers.get(AUDIO_CLIPS[0])).toBeUndefined();
    expect(buffers.get(AUDIO_CLIPS[8])).toBeDefined();
    buffers.clear();
    expect(buffers.stats().bytes).toBe(0);
  });
  it('restores headroom when device-rate resampling overshoots the source peak', async () => {
    context.decodeAudioData.mockResolvedValue(audioBuffer(0.2, 1, 0.8));
    buffers.prepare('pop-bubble', context.asContext());
    await settle();
    expect(buffers.get('pop-bubble')!.getChannelData(0)[0]).toBeCloseTo(0.72);
  });
});
