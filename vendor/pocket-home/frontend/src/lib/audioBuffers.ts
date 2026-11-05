import { clipUrl, type AudioClip } from './audioClips';

export const BUFFER_LIMITS = {
  bytes: 2 * 1024 * 1024,
  pending: 2,
  fileBytes: 100_000,
  seconds: 2,
} as const;

/** A bounded lazy cache. Loading prepares a future tap; it never replays the missed cue. */
export class AudioBuffers {
  private cache = new Map<AudioClip, AudioBuffer>();
  private pending = new Map<
    AudioClip,
    { controller: AbortController; timer: ReturnType<typeof setTimeout> }
  >();
  private failures = new Map<AudioClip, number>();
  private bytes = 0;
  constructor(private now = () => performance.now()) {}

  get(clip: AudioClip): AudioBuffer | undefined {
    const value = this.cache.get(clip);
    if (value) {
      this.cache.delete(clip);
      this.cache.set(clip, value);
    }
    return value;
  }

  prepare(clip: AudioClip, context: BaseAudioContext) {
    if (
      this.cache.has(clip) ||
      this.pending.has(clip) ||
      this.pending.size >= BUFFER_LIMITS.pending ||
      this.now() - (this.failures.get(clip) ?? -Infinity) < 60_000
    )
      return;
    const controller = new AbortController();
    const timeout = setTimeout(() => {
      this.failures.set(clip, this.now());
      controller.abort();
    }, 3000);
    const load = { controller, timer: timeout };
    this.pending.set(clip, load);
    void (async () => {
      try {
        const response = await fetch(clipUrl(clip), {
          signal: controller.signal,
          credentials: 'omit',
        });
        if (
          !response.ok ||
          Number(response.headers.get('content-length')) > BUFFER_LIMITS.fileBytes
        )
          throw new Error('Audio unavailable');
        const bytes = await response.arrayBuffer();
        if (controller.signal.aborted) return;
        if (bytes.byteLength > BUFFER_LIMITS.fileBytes) throw new Error('Oversize audio');
        const buffer = await context.decodeAudioData(bytes);
        if (controller.signal.aborted) return;
        const size = buffer.length * buffer.numberOfChannels * Float32Array.BYTES_PER_ELEMENT;
        if (
          !Number.isFinite(buffer.duration) ||
          buffer.duration <= 0 ||
          buffer.duration > BUFFER_LIMITS.seconds ||
          buffer.numberOfChannels !== 1 ||
          size > BUFFER_LIMITS.bytes
        )
          throw new Error('Invalid audio');
        let peak = 0;
        const signal = buffer.getChannelData(0);
        for (const sample of signal) {
          if (!Number.isFinite(sample) || Math.abs(sample) >= 1) throw new Error('Invalid signal');
          peak = Math.max(peak, Math.abs(sample));
        }
        if (peak < 0.001) throw new Error('Silent audio');
        // Decoding resamples to the device rate and can overshoot PCM peaks.
        // Restore the mix ceiling after resampling, without boosting quiet clips.
        if (peak > 0.72) for (let i = 0; i < signal.length; i++) signal[i] *= 0.72 / peak;
        while (this.bytes + size > BUFFER_LIMITS.bytes) {
          const [key, old] = this.cache.entries().next().value!;
          this.cache.delete(key);
          this.bytes -= old.length * old.numberOfChannels * Float32Array.BYTES_PER_ELEMENT;
        }
        this.cache.set(clip, buffer);
        this.bytes += size;
        this.failures.delete(clip);
      } catch {
        if (!controller.signal.aborted) this.failures.set(clip, this.now());
      } finally {
        clearTimeout(timeout);
        if (this.pending.get(clip) === load) this.pending.delete(clip);
      }
    })();
  }

  cancel() {
    for (const { controller, timer } of this.pending.values()) {
      controller.abort();
      clearTimeout(timer);
    }
    // decodeAudioData cannot be aborted. Keep its slot until it settles, so
    // repeated mute/unmute cannot accumulate unbounded decoder work.
  }
  clear() {
    this.cancel();
    this.cache.clear();
    this.failures.clear();
    this.bytes = 0;
  }
  stats() {
    return { cached: this.cache.size, pending: this.pending.size, bytes: this.bytes };
  }
}
