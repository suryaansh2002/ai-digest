import { captureAudioScope, playInteractionSound } from './sound';
import type { AudioClip } from './audioClips';
import type { InteractionCue } from './soundPalette';

/** Capture before awaiting a save. A late response cannot make sound in a new view/login. */
export function beginInteraction() {
  const scope = captureAudioScope();
  const operationId = crypto.randomUUID();
  return (event: InteractionCue, clip?: AudioClip) =>
    scope === captureAudioScope() && playInteractionSound(event, { scope, operationId, clip });
}
