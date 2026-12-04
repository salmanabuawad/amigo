// The level wave next to Amigo's state: seven bars, animated by state in CSS (blinking while the sources are searched,
// moving while the answer is written, faint when idle). Main's microphone level (--lvl) is gone with the microphone.
import type { AmigoState } from '../i18n';

export function Wave({ state }: { state: AmigoState }) {
  return (
    <div className="wave" data-state={state} aria-hidden="true">
      {[0, 1, 2, 3, 4, 5, 6].map((i) => <span key={i} />)}
    </div>
  );
}
