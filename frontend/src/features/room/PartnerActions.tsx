import { useEffect } from 'react';
import { useAreas } from '../../data/areas';
import { useLive } from '../../data/live';
import { bus } from '../../game/bus';
import { useEdit } from '../decorate/editStore';
import { hidePartnerActions, usePartnerUi } from './partnerUi';

const HIDE_AFTER_MS = 6000;

/**
 * What you can do with your partner after tapping them in the room: wave. Like the pet bar it goes away by
 * itself and never outlives the room view it was opened in.
 */
export function PartnerActions({ partnerName }: { partnerName?: string }) {
  const epoch = usePartnerUi((s) => s.actionViewEpoch);
  const editing = useEdit((s) => s.editing);
  const partnerHere = useLive((s) => s.partner !== null);
  const areas = useAreas();
  const here = epoch !== null && epoch === areas.viewEpoch;

  useEffect(() => {
    if (epoch !== null && (!here || editing || !partnerHere)) hidePartnerActions();
  }, [epoch, here, editing, partnerHere]);

  useEffect(() => {
    if (epoch === null) return;
    const timer = setTimeout(hidePartnerActions, HIDE_AFTER_MS);
    return () => clearTimeout(timer);
  }, [epoch]);

  if (epoch === null || !here || editing || !partnerHere) return null;
  const name = partnerName ?? 'your partner';
  return (
    <div className="pet-bar" role="group" aria-label={`${name} actions`}>
      <div className="min-w-0 flex-1 text-sm">
        <p className="truncate font-pixel">{name}</p>
        <p className="text-xs" role="status">
          Say hello
        </p>
      </div>
      <button
        type="button"
        className="pixel-quiet"
        aria-label={`Wave to ${name}`}
        onClick={() => {
          bus.emit('requestWave', { epoch });
          hidePartnerActions();
        }}
      >
        👋 Wave
      </button>
    </div>
  );
}
