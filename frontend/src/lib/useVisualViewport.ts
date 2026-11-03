import { useEffect, useState } from 'react';

export type ViewportBox = { height: number; offsetTop: number };

const read = (): ViewportBox => {
  const vv = typeof window === 'undefined' ? undefined : window.visualViewport;
  return vv ? { height: vv.height, offsetTop: vv.offsetTop } : { height: typeof window === 'undefined' ? 0 : window.innerHeight, offsetTop: 0 };
};

/**
 * The part of the screen you can actually see. On iPhone the keyboard covers the page without resizing it,
 * so a fixed bar anchored to the page bottom ends up under the keyboard; sizing to the visual viewport
 * keeps it above.
 */
export function useVisualViewport(): ViewportBox {
  const [box, setBox] = useState(read);
  useEffect(() => {
    const update = () => setBox(read());
    const vv = window.visualViewport;
    vv?.addEventListener('resize', update);
    vv?.addEventListener('scroll', update);
    window.addEventListener('resize', update);
    update();
    return () => {
      vv?.removeEventListener('resize', update);
      vv?.removeEventListener('scroll', update);
      window.removeEventListener('resize', update);
    };
  }, []);
  return box;
}
