import type { ReactNode } from "react";
import { BrandLink, ThemeToggle } from "./AppHeader";

/** The floor plan VisionDecor's optimiser produced for a real generated
 * design (a 300 x 350 cm Scandinavian bedroom, layout score 0.79, every
 * placement check passed) — the same data the landing page shows, with the
 * long catalog names shortened to fit their boxes. */
function RealFloorPlan() {
  const grid = [78, 128, 178, 228, 278];
  const rows = [118, 168, 218, 268, 318, 368];
  return (
    <svg viewBox="10 54 336 384" fontFamily="Host Grotesk, sans-serif" role="img" aria-label="Floor plan of a 300 by 350 cm bedroom: a bed, a pendant lamp and a plant placed around an existing wardrobe, with the door and window kept clear">
      <rect x="28" y="68" width="300" height="350" fill="#ffffff" stroke="#2a2622" strokeWidth="4" />
      <g stroke="#eee6d8" strokeWidth="1">
        {grid.map((x) => <line key={`v${x}`} x1={x} y1={68} x2={x} y2={418} />)}
        {rows.map((y) => <line key={`h${y}`} x1={28} y1={y} x2={328} y2={y} />)}
      </g>
      <text x="178" y="434" textAnchor="middle" fontSize="11" fill="#746c63">300 cm</text>
      <text x="18" y="243" textAnchor="middle" fontSize="11" fill="#746c63" transform="rotate(-90 18 243)">350 cm</text>
      <line x1="48" y1="68" x2="128" y2="68" stroke="#b5794a" strokeWidth="8" strokeLinecap="round" />
      <path d="M 48 68 A 80 80 0 0 1 48 148" fill="none" stroke="#b5794a" strokeWidth="1.5" strokeDasharray="6,4" opacity="0.6" />
      <line x1="178" y1="418" x2="298" y2="418" stroke="#5b8fb0" strokeWidth="8" strokeLinecap="round" />
      <rect x="270.5" y="318" width="55" height="100" fill="#d8cfc0" stroke="#8a7d64" strokeWidth="2" rx="4" />
      <text x="298" y="371" textAnchor="middle" fontSize="11" fill="#2a2622">Wardrobe</text>
      <rect x="38" y="158.3" width="48.1" height="38.9" fill="#c2e0d9" stroke="#4d8a74" strokeWidth="2" rx="4" />
      <text x="62.1" y="181" textAnchor="middle" fontSize="11" fill="#2a2622">Plant</text>
      <rect x="48.8" y="197.8" width="204.6" height="165.3" fill="#e0b8b0" stroke="#a06a5c" strokeWidth="2" rx="4" />
      <text x="151.1" y="276" textAnchor="middle" fontSize="13" fill="#2a2622">NODELAND bed</text>
      <text x="151.1" y="292" textAnchor="middle" fontSize="10" fill="#746c63">205 × 165 cm</text>
      <rect x="128.3" y="108.1" width="45" height="45" fill="#f0e2a8" stroke="#a68f2e" strokeWidth="2" rx="4" />
      <text x="150.8" y="134" textAnchor="middle" fontSize="11" fill="#2a2622">Lamp</text>
    </svg>
  );
}

export function AuthLayout({ children }: { children: ReactNode }) {
  return (
    <div className="auth-page">
      <main className="auth-page__main" style={{ position: "relative" }}>
        <div className="auth-page__brand" style={{ display: "flex", alignItems: "center", gap: 8, right: "clamp(24px, 6vw, 96px)" }}>
          <BrandLink to="/" />
          <span style={{ marginLeft: "auto" }}>
            <ThemeToggle />
          </span>
        </div>
        {children}
      </main>
      <aside className="auth-visual" aria-label="An example result">
        <div className="auth-visual__plan">
          <RealFloorPlan />
        </div>
        <div className="auth-visual__float">
          <div className="auth-visual__float-row">
            <span>Layout score</span>
            <span className="num">0.79</span>
          </div>
          <strong>All 5 placement checks passed</strong>
        </div>
        <p className="auth-visual__caption">
          A real layout from VisionDecor: furniture picked for a Scandinavian bedroom on a ₹60,000 budget, placed
          so the door swings free and the window stays clear.
        </p>
      </aside>
    </div>
  );
}
