// Our own flat drawings of the packaging types (docs/design.md, Icons and illustrations).
// Side views on a 64 x 48 grid; colours from the tokens. Decorative: the card shows the name.

const WOOD = '#f6d5a3';
const WOOD_LINE = '#b47220';
const NAVY = '#0f2a44';
const BOX = '#e8f0fa';

/** Deck boards on three blocks; `width` is the visible length of the pallet. */
function Pallet({ x, width, boards }: { x: number; width: number; boards: number }) {
  const gap = (width - boards * 6) / Math.max(boards - 1, 1);
  return (
    <g stroke={WOOD_LINE} strokeWidth="1.2" fill={WOOD}>
      <rect x={x} y={36} width={width} height={3} rx={0.5} />
      {[0, 0.5, 1].map((f) => (
        <rect key={f} x={x + f * (width - 8)} y={39} width={8} height={4} />
      ))}
      <rect x={x} y={43} width={width} height={2.5} rx={0.5} />
      {Array.from({ length: boards }, (_, i) => (
        <line key={i} x1={x + 3 + i * (6 + gap)} y1={36.5} x2={x + 3 + i * (6 + gap)} y2={38.5} />
      ))}
    </g>
  );
}

function Load({ x, width, height }: { x: number; width: number; height: number }) {
  return (
    <rect
      x={x}
      y={36 - height}
      width={width}
      height={height}
      rx={2}
      fill={BOX}
      stroke={NAVY}
      strokeWidth="1.4"
    />
  );
}

const DRAWINGS: Record<string, React.ReactNode> = {
  EUP: (
    <>
      <Load x={8} width={48} height={22} />
      <Pallet x={8} width={48} boards={5} />
    </>
  ),
  ONE_WAY: (
    <>
      <Load x={8} width={48} height={22} />
      <Pallet x={8} width={48} boards={3} />
    </>
  ),
  HALF_PAL: (
    <>
      <Load x={18} width={30} height={22} />
      <Pallet x={18} width={30} boards={3} />
    </>
  ),
  IND_PAL: (
    <>
      <Load x={4} width={56} height={22} />
      <Pallet x={4} width={56} boards={7} />
    </>
  ),
  GITTERBOX: (
    <>
      <g stroke={NAVY} strokeWidth="1.2" fill="#ffffff">
        <rect x={7} y={12} width={50} height={24} rx={1} />
        {[17, 27, 37, 47].map((x) => (
          <line key={x} x1={x} y1={12} x2={x} y2={36} />
        ))}
        {[20, 28].map((y) => (
          <line key={y} x1={7} y1={y} x2={57} y2={y} />
        ))}
      </g>
      <g fill={NAVY}>
        <rect x={7} y={36} width={6} height={8} />
        <rect x={51} y={36} width={6} height={8} />
        <rect x={7} y={36} width={50} height={3} />
      </g>
    </>
  ),
  CARTON: (
    <g stroke={WOOD_LINE} strokeWidth="1.4">
      <rect x={14} y={14} width={36} height={30} rx={1.5} fill={WOOD} />
      <line x1={32} y1={14} x2={32} y2={26} stroke={NAVY} strokeWidth="3" />
      <rect x={38} y={34} width={9} height={6} fill="#ffffff" strokeWidth="1" />
    </g>
  ),
  OTHER: (
    <g stroke={NAVY} strokeWidth="1.4" fill={BOX}>
      <path d="M12 20 32 10 52 20 52 40 32 46 12 40Z" />
      <path d="M12 20 32 28 52 20M32 28V46" fill="none" />
    </g>
  ),
};

export function PackagingIcon({ code, size = 56 }: { code: string; size?: number }) {
  return (
    <svg
      viewBox="0 0 64 48"
      width={size}
      height={(size * 48) / 64}
      aria-hidden
      focusable="false"
      style={{ flex: 'none' }}
    >
      {DRAWINGS[code] ?? DRAWINGS.OTHER}
    </svg>
  );
}
