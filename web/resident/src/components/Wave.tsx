// The level wave next to Amigo's state: seven bars, animated by state in CSS; while listening the bars follow the
// microphone level (--lvl), set directly on the element.
import { useEffect, useRef } from 'react';
import type { AmigoState } from '../i18n';
import { onLevel } from '../engine';

export function Wave({ state }: { state: AmigoState }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => onLevel((l) => ref.current?.style.setProperty('--lvl', String(Math.min(1, l * 9)))), []);
  return (
    <div ref={ref} className="wave" data-state={state} aria-hidden="true">
      {[0, 1, 2, 3, 4, 5, 6].map((i) => <span key={i} />)}
    </div>
  );
}
