import { vi } from 'vitest';

export class AudioNodeFake {
  onended: (() => void) | null = null;
  buffer: AudioBuffer | null = null;
  type = '';
  frequency = { value: 0 };
  gain = {
    value: 1,
    setValueAtTime: vi.fn(),
    exponentialRampToValueAtTime: vi.fn(),
    linearRampToValueAtTime: vi.fn(),
    cancelScheduledValues: vi.fn(),
  };
  connect = vi.fn(() => this);
  disconnect = vi.fn();
  start = vi.fn();
  stop = vi.fn();
  finish() {
    const ended = this.onended;
    this.onended = null;
    ended?.();
  }
}

export function audioBuffer(seconds = 0.2, channels = 1, sample = 0.1): AudioBuffer {
  const signal = new Float32Array(Math.floor(seconds * 48_000)).fill(sample);
  return {
    duration: seconds,
    numberOfChannels: channels,
    length: Math.floor(seconds * 48_000),
    getChannelData: () => signal,
  } as unknown as AudioBuffer;
}

export class AudioContextFake {
  static instances: AudioContextFake[] = [];
  state = 'suspended';
  currentTime = 0;
  destination = new AudioNodeFake();
  onstatechange: (() => void) | null = null;
  sources: AudioNodeFake[] = [];
  oscillators: AudioNodeFake[] = [];
  gains: AudioNodeFake[] = [];
  constructor() {
    AudioContextFake.instances.push(this);
  }
  change(state: string) {
    this.state = state;
    this.onstatechange?.();
  }
  resume = vi.fn(async () => {
    this.change('running');
  });
  suspend = vi.fn(async () => {
    this.change('suspended');
  });
  close = vi.fn(async () => {
    this.change('closed');
  });
  createBuffer = vi.fn(() => audioBuffer(1 / 22050, 1, 0));
  createBufferSource = vi.fn(() => {
    const node = new AudioNodeFake();
    this.sources.push(node);
    return node;
  });
  createOscillator = vi.fn(() => {
    const node = new AudioNodeFake();
    this.oscillators.push(node);
    return node;
  });
  createGain = vi.fn(() => {
    const node = new AudioNodeFake();
    this.gains.push(node);
    return node;
  });
  decodeAudioData = vi.fn(async () => audioBuffer());
  asContext() {
    return this as unknown as AudioContext;
  }
  finish() {
    for (const node of [...this.sources, ...this.oscillators]) node.finish();
  }
}
