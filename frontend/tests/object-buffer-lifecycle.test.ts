import { beforeEach, expect, it, vi } from 'vitest';
import { AudioBuffers, BUFFER_LIMITS } from '../src/lib/audioBuffers';
import { AudioContextFake, audioBuffer } from './support/audio';
import { deferred } from './support/http';

let context: AudioContextFake, buffers: AudioBuffers;
beforeEach(() => {
  context = new AudioContextFake();
  buffers = new AudioBuffers();
  vi.stubGlobal(
    'fetch',
    vi.fn(async () => new Response(new Uint8Array([1, 2, 3]))),
  );
});
it('holds non-abortable decoder slots across repeated cancellation and never caches obsolete results', async () => {
  const decode = deferred<AudioBuffer>();
  context.decodeAudioData.mockReturnValue(decode.promise);
  const first = buffers.prepare('object-calm', context.asContext()),
    second = buffers.prepare('object-playful', context.asContext());
  await vi.waitFor(() => expect(context.decodeAudioData).toHaveBeenCalledTimes(2));
  for (let n = 0; n < 40; n++) {
    buffers.clear();
    buffers.prepare('object-evening', context.asContext());
  }
  expect(fetch).toHaveBeenCalledTimes(2);
  expect(buffers.stats().pending).toBe(2);
  decode.resolve(audioBuffer(8));
  await first;
  await second;
  expect(buffers.stats()).toEqual({ cached: 0, pending: 0, bytes: 0 });
});
it('bounds decoded memory while loading every eight-second track', async () => {
  context.decodeAudioData.mockImplementation(async () => audioBuffer(8));
  for (const clip of ['object-calm', 'object-playful', 'object-evening'] as const) {
    await buffers.prepare(clip, context.asContext());
    expect(buffers.stats().bytes).toBeLessThanOrEqual(BUFFER_LIMITS.bytes);
  }
  expect(buffers.get('object-calm')).toBeUndefined();
  expect(buffers.get('object-evening')).toBeDefined();
  expect(buffers.stats().cached).toBe(1);
  buffers.clear();
});
it('rejects excessive music duration, oversized files and stereo instead of weakening short-cue limits', async () => {
  context.decodeAudioData
    .mockResolvedValueOnce(audioBuffer(9))
    .mockResolvedValueOnce(audioBuffer(8, 2));
  await buffers.prepare('object-calm', context.asContext());
  await buffers.prepare('object-playful', context.asContext());
  vi.mocked(fetch).mockImplementationOnce(async () => new Response(new Uint8Array(300001)));
  await buffers.prepare('object-evening', context.asContext());
  expect(context.decodeAudioData).toHaveBeenCalledTimes(2);
  expect(buffers.stats().cached).toBe(0);
});
