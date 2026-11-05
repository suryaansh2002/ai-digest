// Deterministic PCM review renderer. This is tooling, not the production audio engine.
export const REVIEW_SAMPLE_RATE = 24_000;
const TARGET_RMS = 0.12;
const PEAK_LIMIT = 0.72;

type Envelope = { t: number; d: number; gain?: number; decay?: number };
export type ReviewLayer = Envelope &
  (
    | { kind: 'tone'; f: number; end?: number; wave?: OscillatorType; tremolo?: number }
    | { kind: 'noise'; cutoff: number; seed?: number }
  );

export function renderLayers(layers: readonly ReviewLayer[]): Float32Array {
  const duration = Math.max(...layers.map((layer) => layer.t + layer.d)) + 0.025;
  if (!layers.length || !Number.isFinite(duration) || duration <= 0 || duration > 2) {
    throw new Error('Review clips must contain layers and last at most two seconds');
  }
  const pcm = new Float32Array(Math.ceil(duration * REVIEW_SAMPLE_RATE));
  for (const layer of layers) {
    if (layer.d <= 0 || layer.t < 0 || !Number.isFinite(layer.gain ?? 1))
      throw new Error('Invalid sound layer');
    let phase = 0;
    let filtered = 0;
    let seed = layer.kind === 'noise' ? (layer.seed ?? 7381) : 0;
    for (let i = 0; i < Math.floor(layer.d * REVIEW_SAMPLE_RATE); i++) {
      const time = i / REVIEW_SAMPLE_RATE;
      const progress = time / layer.d;
      const attack = Math.min(1, time / Math.min(0.006, layer.d * 0.1));
      const release = Math.min(1, (layer.d - time) / 0.008);
      const envelope = attack * release * Math.pow(1 - progress, layer.decay ?? 1.8);
      let value: number;
      if (layer.kind === 'noise') {
        seed ^= seed << 13;
        seed ^= seed >>> 17;
        seed ^= seed << 5;
        const white = (seed >>> 0) / 2_147_483_648 - 1;
        const alpha = 1 - Math.exp((-2 * Math.PI * layer.cutoff) / REVIEW_SAMPLE_RATE);
        filtered += alpha * (white - filtered);
        value = filtered;
      } else {
        const frequency = layer.f * Math.pow((layer.end ?? layer.f) / layer.f, progress);
        phase += frequency / REVIEW_SAMPLE_RATE;
        const sine = Math.sin(2 * Math.PI * phase);
        switch (layer.wave ?? 'sine') {
          case 'triangle':
            value = (2 / Math.PI) * Math.asin(sine);
            break;
          case 'square':
            value = sine >= 0 ? 1 : -1;
            break;
          case 'sawtooth':
            value = 2 * (phase - Math.floor(phase)) - 1;
            break;
          default:
            value = sine;
        }
        if (layer.tremolo) value *= 0.65 + 0.35 * Math.sin(2 * Math.PI * layer.tremolo * time);
      }
      pcm[Math.round(layer.t * REVIEW_SAMPLE_RATE) + i] += value * envelope * (layer.gain ?? 1);
    }
  }
  return pcm;
}

export function audioLevels(pcm: Float32Array) {
  let peak = 0;
  let sum = 0;
  for (const sample of pcm) {
    if (!Number.isFinite(sample)) throw new Error('Non-finite audio sample');
    peak = Math.max(peak, Math.abs(sample));
    sum += sample * sample;
  }
  return {
    peak,
    rms: Math.sqrt(sum / Math.max(1, pcm.length)),
    seconds: pcm.length / REVIEW_SAMPLE_RATE,
  };
}

/** Balance review audibility; the audition level is independent of the eventual in-game mix. */
export function balanceClip(input: Float32Array): Float32Array {
  const { peak, rms } = audioLevels(input);
  if (peak < 1e-8 || rms < 1e-8) throw new Error('Silent review clip');
  const scale = Math.min(TARGET_RMS / rms, PEAK_LIMIT / peak);
  return Float32Array.from(input, (sample) => sample * scale);
}

export function encodeWav(pcm: Float32Array): Buffer {
  const wav = Buffer.alloc(44 + pcm.length * 2);
  wav.write('RIFF', 0);
  wav.writeUInt32LE(wav.length - 8, 4);
  wav.write('WAVEfmt ', 8);
  wav.writeUInt32LE(16, 16);
  wav.writeUInt16LE(1, 20);
  wav.writeUInt16LE(1, 22);
  wav.writeUInt32LE(REVIEW_SAMPLE_RATE, 24);
  wav.writeUInt32LE(REVIEW_SAMPLE_RATE * 2, 28);
  wav.writeUInt16LE(2, 32);
  wav.writeUInt16LE(16, 34);
  wav.write('data', 36);
  wav.writeUInt32LE(pcm.length * 2, 40);
  pcm.forEach((sample, i) => {
    if (!Number.isFinite(sample) || Math.abs(sample) > 1) throw new Error('Invalid or clipped PCM');
    wav.writeInt16LE(Math.round(sample * 32767), 44 + i * 2);
  });
  return wav;
}

/** Read only the pinned uncompressed 16-bit WAV inputs; never execute/download media tooling. */
export function decodeWav(wav: Buffer): Float32Array {
  if (wav.toString('ascii', 0, 4) !== 'RIFF' || wav.toString('ascii', 8, 12) !== 'WAVE')
    throw new Error('Invalid WAV');
  let channels = 0;
  let rate = 0;
  let bytes: Buffer | undefined;
  for (let offset = 12; offset + 8 <= wav.length;) {
    const size = wav.readUInt32LE(offset + 4);
    const end = offset + 8 + size;
    if (end > wav.length) throw new Error('Truncated WAV chunk');
    const kind = wav.toString('ascii', offset, offset + 4);
    if (kind === 'fmt ') {
      if (size < 16 || wav.readUInt16LE(offset + 8) !== 1 || wav.readUInt16LE(offset + 22) !== 16)
        throw new Error('Expected PCM16 WAV');
      channels = wav.readUInt16LE(offset + 10);
      rate = wav.readUInt32LE(offset + 12);
    }
    if (kind === 'data') bytes = wav.subarray(offset + 8, end);
    offset = end + (size % 2);
  }
  if (
    !bytes ||
    ![1, 2].includes(channels) ||
    rate < 8000 ||
    rate > 96000 ||
    bytes.length % (channels * 2)
  )
    throw new Error('Unsupported WAV format');
  const frames = bytes.length / (channels * 2);
  if (frames / rate > 2 || frames < 1) throw new Error('Review input duration out of bounds');
  const mono = Float32Array.from({ length: frames }, (_, i) => {
    let sum = 0;
    for (let channel = 0; channel < channels; channel++)
      sum += bytes!.readInt16LE((i * channels + channel) * 2) / 32768;
    return sum / channels;
  });
  return Float32Array.from({ length: Math.round((frames * REVIEW_SAMPLE_RATE) / rate) }, (_, i) => {
    const position = (i * rate) / REVIEW_SAMPLE_RATE;
    const first = Math.min(frames - 1, Math.floor(position));
    const next = Math.min(frames - 1, first + 1);
    return mono[first] + (mono[next] - mono[first]) * (position - first);
  });
}
