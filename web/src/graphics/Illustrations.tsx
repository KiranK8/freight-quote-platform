// Our own empty-state illustrations (no stock pictures): flat shapes in token colours,
// no text inside. Decorative - the page states the message in words next to them.

const NAVY = '#0f2a44';
const PRIMARY = '#1f5fad';
const PRIMARY_BG = '#e8f0fa';
const TEAL = '#14a3a3';
const AMBER = '#f2a541';
const BORDER = '#e3e8ef';

function Frame({ children, size }: { children: React.ReactNode; size: number }) {
  return (
    <svg
      viewBox="0 0 160 120"
      width={size}
      height={(size * 120) / 160}
      aria-hidden
      focusable="false"
    >
      <ellipse cx="80" cy="108" rx="62" ry="6" fill={BORDER} />
      {children}
    </svg>
  );
}

/** A clipboard with empty lines: no quotes yet. */
export function EmptyQuotesIllustration({ size = 160 }: { size?: number }) {
  return (
    <Frame size={size}>
      <rect
        x="44"
        y="18"
        width="72"
        height="88"
        rx="8"
        fill="#ffffff"
        stroke={NAVY}
        strokeWidth="2"
      />
      <rect x="64" y="12" width="32" height="12" rx="4" fill={PRIMARY} />
      {[42, 58, 74].map((y) => (
        <g key={y}>
          <rect x="56" y={y} width="10" height="8" rx="2" fill={PRIMARY_BG} />
          <rect x="72" y={y + 2} width="32" height="4" rx="2" fill={BORDER} />
        </g>
      ))}
      <circle cx="116" cy="86" r="14" fill={AMBER} />
      <path d="M110 86h12M116 80v12" stroke={NAVY} strokeWidth="2.5" strokeLinecap="round" />
    </Frame>
  );
}

/** A checked inbox: no quotes waiting for approval. */
export function EmptyQueueIllustration({ size = 160 }: { size?: number }) {
  return (
    <Frame size={size}>
      <path
        d="M30 60 48 30h64l18 30v38a6 6 0 0 1-6 6H36a6 6 0 0 1-6-6Z"
        fill="#ffffff"
        stroke={NAVY}
        strokeWidth="2"
      />
      <path d="M30 60h28l6 12h32l6-12h28" fill="none" stroke={NAVY} strokeWidth="2" />
      <circle cx="80" cy="40" r="16" fill={TEAL} />
      <path
        d="m72 40 6 6 10-12"
        fill="none"
        stroke="#ffffff"
        strokeWidth="3"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </Frame>
  );
}

/** A quote sheet with a clock: the price is being checked. */
export function PendingIllustration({ size = 160 }: { size?: number }) {
  return (
    <Frame size={size}>
      <rect
        x="36"
        y="16"
        width="64"
        height="86"
        rx="6"
        fill="#ffffff"
        stroke={NAVY}
        strokeWidth="2"
      />
      {[32, 44, 56, 68].map((y, i) => (
        <rect key={y} x="46" y={y} width={i % 2 ? 30 : 44} height="5" rx="2.5" fill={BORDER} />
      ))}
      <rect x="46" y="82" width="26" height="8" rx="3" fill={PRIMARY_BG} />
      <circle cx="108" cy="72" r="24" fill={AMBER} />
      <circle cx="108" cy="72" r="18" fill="#ffffff" />
      <path d="M108 60v12l8 6" fill="none" stroke={NAVY} strokeWidth="3" strokeLinecap="round" />
    </Frame>
  );
}

/** Two pins and a road: the hero's decoration on navy. */
export function RouteIllustration({ size = 320 }: { size?: number }) {
  return (
    <svg
      viewBox="0 0 320 200"
      width={size}
      height={(size * 200) / 320}
      aria-hidden
      focusable="false"
    >
      <path
        d="M30 170C90 160 80 90 150 96s90-60 140-70"
        fill="none"
        stroke={TEAL}
        strokeWidth="5"
        strokeLinecap="round"
        strokeDasharray="2 14"
      />
      <circle cx="30" cy="170" r="12" fill={TEAL} />
      <circle cx="290" cy="26" r="12" fill="#ffffff" />
      <circle cx="290" cy="26" r="5" fill={NAVY} />
    </svg>
  );
}
