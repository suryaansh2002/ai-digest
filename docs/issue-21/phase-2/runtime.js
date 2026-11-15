(function(){const exports={};
"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.CYCLE = void 0;
exports.poseName = poseName;
exports.sample = sample;
exports.CYCLE = [
    { phase: 'Standing', group: 'standing', index: 0, distance: 28, duration: 600 },
    { phase: 'Approach', group: 'approaching', index: 0, distance: 22, duration: 140 },
    { phase: 'Approach', group: 'approaching', index: 1, distance: 16, duration: 140 },
    { phase: 'Enter', group: 'entry', index: 0, distance: 12, duration: 80 },
    { phase: 'Enter', group: 'entry', index: 1, distance: 6, duration: 80 },
    { phase: 'Enter', group: 'entry', index: 2, distance: 0, duration: 80 },
    { phase: 'Hold', group: 'frames', index: 0, distance: 0, duration: 600 },
    { phase: 'Hold', group: 'frames', index: 1, distance: 0, duration: 600 },
    { phase: 'Hold', group: 'frames', index: 2, distance: 0, duration: 600 },
    { phase: 'Exit', group: 'exit', index: 0, distance: 6, duration: 80 },
    { phase: 'Exit', group: 'exit', index: 1, distance: 12, duration: 80 },
    { phase: 'Exit', group: 'exit', index: 2, distance: 16, duration: 80 },
    { phase: 'Walk away', group: 'walking', index: 2, distance: 22, duration: 140 },
    { phase: 'Standing', group: 'standing', index: 0, distance: 28, duration: 600 },
];
function poseName(view, spotId) {
    const base = view.action === 'sleep' ? `sleep-${view.sleepLength}` : view.facing;
    return spotId === 'B' && ['up', 'down'].includes(base) ? `${base}-pair` : base;
}
function sample(pose, view, tick, mode = 'cycle', reduced = false) {
    const safeTick = Number.isFinite(tick) ? Math.max(0, Math.floor(tick)) : 0;
    const candidates = exports.CYCLE.filter((candidate) => candidate.group === mode);
    const stage = reduced && mode !== 'standing'
        ? exports.CYCLE[6]
        : mode === 'cycle'
            ? exports.CYCLE[safeTick % exports.CYCLE.length]
            : (candidates[safeTick % candidates.length] ?? exports.CYCLE[6]);
    const group = stage.group;
    const frames = pose[group];
    const index = ['frames', 'walking', 'approaching', 'standing'].includes(mode) && !reduced
        ? safeTick
        : stage.index;
    const frame = frames[index % frames.length];
    const facing = view.action === 'sleep' ? 'down' : view.facing;
    const direction = facing === 'left' ? [-1, 0] : facing === 'right' ? [1, 0] : facing === 'up' ? [0, -1] : [0, 1];
    const distance = mode === 'frames' || (reduced && mode !== 'standing') ? 0 : stage.distance;
    return {
        frame,
        phase: stage.phase,
        duration: stage.duration,
        offset: [direction[0] * distance * (view.flipped ? -1 : 1), direction[1] * distance],
        anchored: distance === 0,
        ring: group === 'standing' ||
            group === 'walking' ||
            group === 'approaching' ||
            (group === 'exit' && index >= 1),
    };
}

window.PoseStyleRuntime=exports;})();
