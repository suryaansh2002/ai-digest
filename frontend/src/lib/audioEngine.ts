import { AudioBuffers, type BufferedClip } from './audioBuffers';
import type { ObjectClip } from './objectClips';
import { SOUND_RECIPES, type SoundName, type SoundNote } from './soundPalette';

export type AudioPreferences = { sound: boolean; effectsVolume: number; footsteps: boolean };
export type AudioPriority = 'quiet' | 'normal' | 'important';
export type AudioRequest = {
  key: string;
  recipe: SoundName;
  clip: BufferedClip;
  notes?: readonly SoundNote[];
  priority: AudioPriority;
  cooldownMs: number;
  operationId?: string;
  scope?: number;
  footstep?: boolean;
};
type Voice = { source: AudioScheduledSourceNode; gain: GainNode };
type Cue = { priority: AudioPriority; voices: Set<Voice> };
const RANK = { quiet: 0, normal: 1, important: 2 };
export const AUDIO_LIMITS = {
  cues: 2,
  voices: 8,
  dedupe: 128,
  dedupeMs: 10_000,
  headroom: 0.65,
} as const;

/** One context and mixer; no action queue, timers for playback, or backend dependency. */
export class AudioEngine {
  private context: AudioContext | null = null;
  private master: GainNode | null = null;
  private primer: AudioBufferSourceNode | null = null;
  private lastUnlock = -Infinity;
  private foreground = true;
  private unlocked = false;
  private disposed = false;
  private scope = 0;
  private objectScope = 0;
  private cues = new Set<Cue>();
  private recent = new Map<string, number>();
  private cooldowns = new Map<string, number>();
  private buffers: AudioBuffers;
  private objectLoop: Voice | null = null;
  private retiringLoop: Voice | null = null;
  private resetListeners = new Set<() => void>();
  constructor(
    private createContext: () => AudioContext | null,
    private preferences: AudioPreferences,
    private now = () => performance.now(),
  ) {
    this.buffers = new AudioBuffers(now);
  }

  private enabled() {
    return (
      !this.disposed &&
      this.foreground &&
      this.preferences.sound &&
      this.preferences.effectsVolume > 0
    );
  }
  private volume() {
    if (!this.master || !this.context) return;
    this.master.gain.value = this.enabled()
      ? Math.min(1, this.preferences.effectsVolume) * AUDIO_LIMITS.headroom
      : 0;
  }
  setPreferences(preferences: AudioPreferences) {
    const stepsOff = this.preferences.footsteps && !preferences.footsteps;
    this.preferences = preferences;
    if (!this.enabled()) this.unlocked = false;
    if (!this.enabled() || stepsOff) this.reset();
    try {
      this.volume();
    } catch {
      this.reset();
    }
  }
  setForeground(foreground: boolean) {
    this.foreground = foreground;
    try {
      this.volume();
    } catch {
      this.reset();
    }
    if (!foreground) {
      this.unlocked = false;
      this.reset();
      try {
        void this.context?.suspend().catch(() => undefined);
      } catch {
        /* unsupported */
      }
    }
  }

  /** Invoke only from an eligible foreground gesture. Skipped actions are never replayed here. */
  unlock() {
    if (!this.enabled() || this.now() - this.lastUnlock < 250) return;
    try {
      if (this.context?.state === 'closed') this.releaseContext();
      if (!this.context) {
        const context = this.createContext();
        if (!context) return;
        this.context = context;
        this.master = context.createGain();
        this.master.connect(context.destination);
        this.volume();
        context.onstatechange = () => {
          if (context.state !== 'running') {
            this.unlocked = false;
            this.reset();
          }
        };
      } else if (this.context.state === 'running') {
        this.unlocked = true;
        return;
      }
      const context = this.context;
      const generation = this.objectScope;
      this.lastUnlock = this.now();
      // iOS also needs an actual (silent) source within the gesture.
      if (!this.primer) {
        const source = context.createBufferSource();
        this.primer = source;
        source.buffer = context.createBuffer(1, 1, 22050);
        source.onended = () => {
          try {
            source.disconnect();
          } catch {
            /* unavailable */
          }
          if (this.primer === source) this.primer = null;
        };
        source.connect(this.master!);
        source.start();
      }
      const resumed = context.resume();
      this.unlocked =
        context.state === 'running' && generation === this.objectScope && this.enabled();
      void resumed
        .then(() => {
          if (this.disposed || generation !== this.objectScope || !this.enabled()) {
            // A late unlock must not restart the engine after mute/background/disposal.
            if (!this.enabled()) return context.suspend().catch(() => undefined);
            return;
          }
          if (context.state !== 'running') return;
          this.unlocked = true;
          this.buffers.prepare('pop-bubble', context);
          this.buffers.prepare('place-wood', context);
        })
        .catch(() => undefined);
    } catch {
      this.releaseContext();
    }
  }

  captureScope() {
    return this.scope;
  }
  captureObjectScope() {
    return this.objectScope;
  }
  onReset(listener: () => void) {
    this.resetListeners.add(listener);
    return () => {
      this.resetListeners.delete(listener);
    };
  }
  objectReady(clip: ObjectClip) {
    return (
      this.enabled() &&
      this.unlocked &&
      this.context?.state === 'running' &&
      !!this.buffers.get(clip)
    );
  }
  async prepareObject(clip: ObjectClip) {
    if (!this.enabled() || !this.unlocked || this.context?.state !== 'running') return false;
    const scope = this.objectScope;
    await this.buffers.prepare(clip, this.context);
    return scope === this.objectScope && this.objectReady(clip);
  }
  private releaseLoop(voice: Voice) {
    voice.source.onended = null;
    try {
      voice.source.stop();
    } catch {
      /* already stopped */
    }
    try {
      voice.source.disconnect();
      voice.gain.disconnect();
    } catch {
      /* closed context */
    }
    if (this.retiringLoop === voice) this.retiringLoop = null;
    if (this.objectLoop === voice) this.objectLoop = null;
  }
  stopObjectLoop(fade = true) {
    if (this.retiringLoop) this.releaseLoop(this.retiringLoop);
    const voice = this.objectLoop;
    if (!voice) return;
    this.objectLoop = null;
    if (!fade || !this.context || this.context.state !== 'running') {
      this.releaseLoop(voice);
      return;
    }
    this.retiringLoop = voice;
    try {
      const now = this.context.currentTime;
      voice.gain.gain.cancelScheduledValues(now);
      voice.gain.gain.setValueAtTime(voice.gain.gain.value, now);
      voice.gain.gain.linearRampToValueAtTime(0, now + 0.04);
      voice.source.onended = () => this.releaseLoop(voice);
      voice.source.stop(now + 0.04);
    } catch {
      this.releaseLoop(voice);
    }
  }
  startObjectLoop(clip: ObjectClip, scope: number) {
    if (scope !== this.objectScope || !this.objectReady(clip) || !this.context || !this.master)
      return false;
    this.stopObjectLoop();
    if (this.voiceCount() >= AUDIO_LIMITS.voices) return false;
    let voice: Voice | null = null;
    try {
      const source = this.context.createBufferSource();
      // Own the source before allocating its gain, so partial construction is cleaned too.
      try {
        voice = { source, gain: this.context.createGain() };
      } catch (error) {
        source.disconnect();
        throw error;
      }
      this.objectLoop = voice;
      source.buffer = this.buffers.get(clip)!;
      source.loop = true;
      source.connect(voice.gain);
      voice.gain.connect(this.master);
      voice.gain.gain.setValueAtTime(0, this.context.currentTime);
      voice.gain.gain.linearRampToValueAtTime(0.65, this.context.currentTime + 0.06);
      source.onended = () => {
        if (voice) this.releaseLoop(voice);
      };
      source.start();
      return true;
    } catch {
      if (voice) this.releaseLoop(voice);
      return false;
    }
  }
  prepare(clip: BufferedClip) {
    if (this.enabled() && this.unlocked && this.context?.state === 'running')
      this.buffers.prepare(clip, this.context);
  }
  private end(cue: Cue, voice: Voice, stop: boolean) {
    voice.source.onended = null;
    try {
      if (stop) voice.source.stop();
    } catch {
      /* already ended */
    }
    try {
      voice.source.disconnect();
    } catch {
      /* unusable API */
    }
    try {
      voice.gain.disconnect();
    } catch {
      /* unusable API */
    }
    cue.voices.delete(voice);
    if (!cue.voices.size) this.cues.delete(cue);
  }
  private stop(cue: Cue) {
    for (const voice of [...cue.voices]) this.end(cue, voice, true);
  }
  /** Dismissed menus invalidate short feedback without revoking explicit music consent. */
  resetFeedback() {
    this.scope++;
    for (const cue of [...this.cues]) this.stop(cue);
    this.recent.clear();
    this.cooldowns.clear();
  }
  reset() {
    this.resetFeedback();
    this.objectScope++;
    this.stopObjectLoop(false);
    for (const listener of this.resetListeners) listener();
    this.lastUnlock = -Infinity;
    if (this.primer) {
      this.primer.onended = null;
      try {
        this.primer.stop();
        this.primer.disconnect();
      } catch {
        /* already ended */
      }
      this.primer = null;
    }
    this.buffers.cancel();
  }

  play(request: AudioRequest): boolean {
    if (
      !this.enabled() ||
      !this.unlocked ||
      this.context?.state !== 'running' ||
      !this.master ||
      (request.scope !== undefined && request.scope !== this.scope) ||
      (request.footstep && !this.preferences.footsteps)
    )
      return false;
    const time = this.now();
    for (const [id, expires] of this.recent) if (expires <= time) this.recent.delete(id);
    for (const [key, at] of this.cooldowns) if (time - at > 1000) this.cooldowns.delete(key);
    if (
      (request.operationId && this.recent.has(request.operationId)) ||
      time - (this.cooldowns.get(request.key) ?? -Infinity) < request.cooldownMs
    )
      return false;
    const context = this.context;
    const buffer = this.buffers.get(request.clip);
    const notes: readonly SoundNote[] = request.notes ?? SOUND_RECIPES[request.recipe];
    const count = buffer ? 1 : notes.length;
    // Important results may replace quieter feedback. Quiet taps never evict a result.
    while (this.cues.size >= AUDIO_LIMITS.cues || this.voiceCount() + count > AUDIO_LIMITS.voices) {
      const victim = [...this.cues]
        .filter((cue) => RANK[cue.priority] < RANK[request.priority])
        .sort((a, b) => RANK[a.priority] - RANK[b.priority])[0];
      if (!victim) return false;
      this.stop(victim);
    }
    const cue: Cue = { priority: request.priority, voices: new Set() };
    this.cues.add(cue);
    try {
      const add = <T extends AudioScheduledSourceNode>(
        source: T,
      ): { source: T; gain: GainNode } => {
        let gain: GainNode;
        try {
          gain = context.createGain();
        } catch (error) {
          try {
            source.disconnect();
          } catch {
            /* unavailable */
          }
          throw error;
        }
        const voice = { source, gain };
        cue.voices.add(voice);
        source.onended = () => this.end(cue, voice, false);
        source.connect(gain);
        gain.connect(this.master!);
        return voice;
      };
      const start = context.currentTime;
      if (buffer) {
        const { source, gain } = add(context.createBufferSource());
        source.buffer = buffer;
        gain.gain.value = request.footstep ? 0.45 : 1;
        source.start(start);
        source.stop(start + buffer.duration + 0.02);
      } else {
        for (const note of notes) {
          const { source, gain } = add(context.createOscillator());
          source.type = note.type ?? 'square';
          source.frequency.value = note.f;
          gain.gain.setValueAtTime(0.0001, start + note.t);
          gain.gain.exponentialRampToValueAtTime(note.v ?? 0.06, start + note.t + 0.01);
          gain.gain.exponentialRampToValueAtTime(0.0001, start + note.t + note.d);
          source.start(start + note.t);
          source.stop(start + note.t + note.d + 0.02);
        }
        this.buffers.prepare(request.clip, context);
      }
      if (this.cooldowns.size >= AUDIO_LIMITS.dedupe)
        this.cooldowns.delete(this.cooldowns.keys().next().value!);
      this.cooldowns.set(request.key, time);
      if (request.operationId) {
        if (this.recent.size >= AUDIO_LIMITS.dedupe)
          this.recent.delete(this.recent.keys().next().value!);
        this.recent.set(request.operationId, time + AUDIO_LIMITS.dedupeMs);
      }
      return true;
    } catch {
      this.stop(cue);
      this.cues.delete(cue);
      return false;
    }
  }
  private voiceCount() {
    return (
      [...this.cues].reduce((sum, cue) => sum + cue.voices.size, 0) +
      Number(!!this.objectLoop) +
      Number(!!this.retiringLoop)
    );
  }
  stats() {
    return {
      cues: this.cues.size,
      voices: this.voiceCount(),
      dedupe: this.recent.size,
      scope: this.scope,
      objectLoops: Number(!!this.objectLoop),
      retiringLoops: Number(!!this.retiringLoop),
      ...this.buffers.stats(),
    };
  }
  private releaseContext() {
    this.unlocked = false;
    this.reset();
    this.buffers.clear();
    const context = this.context;
    this.context = null;
    try {
      this.master?.disconnect();
    } catch {
      /* unavailable */
    }
    this.master = null;
    if (context) {
      context.onstatechange = null;
      try {
        void context.close().catch(() => undefined);
      } catch {
        /* already closed */
      }
    }
  }
  dispose() {
    this.disposed = true;
    this.releaseContext();
  }
}
