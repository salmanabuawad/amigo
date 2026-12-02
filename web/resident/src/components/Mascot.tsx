// AMIGO mascot: a friendly robot with headphones (original artwork, from static/chat.js). Parts are animated by its
// state in CSS: welcoming (waves) · listening (headphones glow) · thinking (looks up, dots) · speaking (mouth moves) ·
// completed (check badge) · clarify (question badge). The mouth also follows the voice (lips.ts sets --mouth).
import type { AmigoState } from '../i18n';

export function Mascot({ cls, state }: { cls: string; state: AmigoState }) {
  return (
    <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 134" role="img" aria-label="AMIGO" className={`amigo ${cls}`} data-state={state}>
      <g className="rings" fill="none" stroke="#00B8D4" strokeWidth="2.5"><circle cx="58" cy="48" r="46" /><circle cx="58" cy="48" r="54" /></g>
      <g className="whole">
        <g className="body" stroke="#9DB5D6" strokeWidth="1.2" fill="#F4F8FD">
          <path d="M28 96c-6 2-14 12-10 18 3 5 10 2 14-4" />
          <rect x="30" y="80" width="56" height="46" rx="18" fill="#FFFFFF" />
          <text x="58" y="117" textAnchor="middle" fontFamily="Arial, sans-serif" fontWeight="900" fontSize="26" fill="#0078D4" stroke="none">A</text>
        </g>
        <g className="arm" stroke="#9DB5D6" strokeWidth="1.2" fill="#F4F8FD">
          <path d="M86 92c8-6 13-16 18-24 2-4 7-3 7 1 0 7-9 22-19 30" />
          <g transform="translate(104 58) rotate(-15)">
            <rect x="-7" y="-10" width="14" height="16" rx="6" />
            <rect x="-6" y="-17" width="3.5" height="9" rx="1.7" /><rect x="-2" y="-19" width="3.5" height="10" rx="1.7" /><rect x="2" y="-17" width="3.5" height="9" rx="1.7" />
          </g>
        </g>
        <g className="head">
          <ellipse cx="58" cy="46" rx="40" ry="36" fill="#FFFFFF" stroke="#9DB5D6" strokeWidth="1.2" />
          <g className="phones">
            <path d="M18 42a40 40 0 0 1 80 0" fill="none" stroke="#0078D4" strokeWidth="7" strokeLinecap="round" />
            <rect x="9" y="36" width="15" height="26" rx="7" fill="#0078D4" /><rect x="92" y="36" width="15" height="26" rx="7" fill="#0078D4" />
          </g>
          <rect x="28" y="28" width="60" height="38" rx="19" fill="#13254A" />
          <g className="eyes">
            <path d="M39 46c2-5 9-5 11 0" fill="none" stroke="#3DF2FF" strokeWidth="4" strokeLinecap="round" />
            <path d="M66 46c2-5 9-5 11 0" fill="none" stroke="#3DF2FF" strokeWidth="4" strokeLinecap="round" />
          </g>
          <path className="mouth" d="M50 55c4 4 12 4 16 0" fill="none" stroke="#3DF2FF" strokeWidth="3.5" strokeLinecap="round" />
          <ellipse className="mouth-open" cx="58" cy="57" rx="6" ry="3.5" fill="#3DF2FF" />
        </g>
      </g>
      <g className="dots" fill="#0078D4"><circle cx="96" cy="14" r="3.5" /><circle cx="106" cy="8" r="3.5" /><circle cx="116" cy="4" r="3.5" /></g>
      <g className="badge-ok"><circle cx="102" cy="16" r="12" fill="#22C55E" /><path d="M96 16l4 4 8-8" fill="none" stroke="#fff" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" /></g>
      <g className="badge-q"><circle cx="102" cy="16" r="12" fill="#FFC107" /><text x="102" y="22" textAnchor="middle" fontFamily="Arial, sans-serif" fontWeight="900" fontSize="17" fill="#102039">?</text></g>
    </svg>
  );
}
