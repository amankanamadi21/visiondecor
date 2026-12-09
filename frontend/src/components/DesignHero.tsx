import { useEffect, useRef, useState } from "react";
import type { Layout, Recommendation } from "../api/types";
import { CompareSlider } from "./CompareSlider";
import { FloorPlanView } from "./FloorPlanView";
import { Icon } from "./Icon";
import { formatMoney } from "./roomTypes";
import { CountUp, reducedMotion } from "../motion/motion";

type Box = { x: number; y: number; w: number; h: number };

/** Where two renders differ, from their real pixels: both images are drawn
 * small on a canvas and the bounding box of clearly changed pixels is
 * returned (as fractions of the image). null when nothing changed or the
 * images can't be read. */
async function changedRegion(a: string, b: string): Promise<Box | null> {
  const load = async (src: string) => {
    const blob = await (await fetch(src, { credentials: "include" })).blob();
    return createImageBitmap(blob);
  };
  const [ia, ib] = await Promise.all([load(a), load(b)]);
  const W = 96, H = Math.round((96 * ia.height) / ia.width);
  const px = (img: ImageBitmap) => {
    const c = document.createElement("canvas");
    c.width = W; c.height = H;
    const ctx = c.getContext("2d")!;
    ctx.drawImage(img, 0, 0, W, H);
    return ctx.getImageData(0, 0, W, H).data;
  };
  const da = px(ia), db = px(ib);
  let x0 = W, y0 = H, x1 = -1, y1 = -1, n = 0;
  for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
    const i = (y * W + x) * 4;
    const d = Math.abs(da[i] - db[i]) + Math.abs(da[i + 1] - db[i + 1]) + Math.abs(da[i + 2] - db[i + 2]);
    if (d > 90) { n++; x0 = Math.min(x0, x); y0 = Math.min(y0, y); x1 = Math.max(x1, x); y1 = Math.max(y1, y); }
  }
  if (n < 12 || x1 < 0) return null; // ponytail: plain threshold on a 96px thumbnail; fine for "show roughly where"
  return { x: x0 / W, y: y0 / H, w: (x1 - x0 + 1) / W, h: (y1 - y0 + 1) / H };
}

interface DesignHeroProps {
  layout: Layout | null;
  recommendation: Recommendation;
  currency: string;
  originalSrc: string | null;
  vizSrc: string | null;
  beforeLabel: string;
  onRefine: () => void;
}

/** The showpiece at the top of a design: the redesigned room (a before/after
 * slider when both images exist, else the floor plan), beside a sticky
 * summary of the real numbers. */
export function DesignHero({ layout, recommendation, currency, originalSrc, vizSrc, beforeLabel, onRefine }: DesignHeroProps) {
  const prevViz = useRef<string | null>(vizSrc);
  const [changed, setChanged] = useState<Box | null>(null);

  // A new iteration's image cross-fades in (keyed <img>) and, where the
  // pixels actually changed, an outline pulses briefly.
  useEffect(() => {
    const before = prevViz.current;
    prevViz.current = vizSrc;
    if (!before || !vizSrc || before === vizSrc || reducedMotion()) return;
    let cancelled = false;
    let timer = 0;
    changedRegion(before, vizSrc)
      .then((box) => {
        if (cancelled || !box) return;
        setChanged(box);
        timer = window.setTimeout(() => setChanged(null), 2600);
      })
      .catch(() => {});
    // Clear on the next image too: otherwise an outline still showing when a
    // newer render arrives (whose own diff finds nothing) stays forever.
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
      setChanged(null);
    };
  }, [vizSrc]);

  const viz = layout?.visualization;
  const spent = recommendation.total_cost / Math.max(recommendation.budget, 1);
  const passed = layout ? Object.values(layout.constraints_satisfied).filter(Boolean).length : 0;
  const checks = layout ? Object.keys(layout.constraints_satisfied).length : 0;

  return (
    <section className="detail-hero" aria-label="Design overview">
      <div className="detail-hero__media" data-reveal>
        {vizSrc && originalSrc ? (
          <div className="detail-hero__frame">
            <CompareSlider
              key={vizSrc}
              className="detail-hero__slider"
              before={originalSrc}
              after={vizSrc}
              beforeAlt={`${beforeLabel}, before the redesign`}
              afterAlt="The room after the redesign"
            />
            {changed && <ChangeOutline box={changed} />}
          </div>
        ) : vizSrc ? (
          <div className="detail-hero__frame">
            <img key={vizSrc} className="detail-hero__img" src={vizSrc} alt="The room after the redesign" decoding="async" />
            {changed && <ChangeOutline box={changed} />}
          </div>
        ) : layout?.floorplan_svg ? (
          <div className="detail-hero__plan">
            <FloorPlanView svg={layout.floorplan_svg} animate />
          </div>
        ) : null}
        <p className="provenance">
          <Icon name="info" size={14} />
          {viz
            ? `Image by ${viz.provider}${viz.structure_preserving ? ", edited from the photo" : ""}: an artistic impression. The floor plan is the exact record.`
            : "Floor plan computed by the layout optimiser: the exact record of where everything goes."}
        </p>
      </div>

      <aside className="detail-hero__summary" data-reveal style={{ ["--i" as string]: 1 }}>
        <span className="stat__label">Total cost</span>
        <CountUp className="detail-hero__total display-num" value={recommendation.total_cost} format={(n) => formatMoney(currency, Math.round(n))} />
        <div className={`budget-meter${recommendation.within_budget ? "" : " budget-meter--over"}`} aria-hidden="true">
          <div className="budget-meter__fill" style={{ width: `${Math.min(100, spent * 100)}%` }} />
        </div>
        <p className={recommendation.within_budget ? "within-budget" : "over-budget"}>
          {recommendation.within_budget
            ? `${formatMoney(currency, recommendation.budget - recommendation.total_cost)} left of ${formatMoney(currency, recommendation.budget)}`
            : `${formatMoney(currency, recommendation.total_cost - recommendation.budget)} over ${formatMoney(currency, recommendation.budget)}`}
        </p>
        <dl className="detail-hero__facts">
          <div><dt>Pieces</dt><dd className="num">{recommendation.items.length}</dd></div>
          {layout && <div><dt>Layout score</dt><dd><CountUp className="num" value={layout.layout_score} format={(n) => n.toFixed(2)} /></dd></div>}
          {layout && <div><dt>Checks passed</dt><dd className="num">{passed}/{checks}</dd></div>}
          <div><dt>Iteration</dt><dd className="num">{recommendation.iteration}</dd></div>
        </dl>
        <button type="button" className="button-primary detail-hero__cta" onClick={onRefine}>
          <Icon name="chat" size={16} />
          Refine with chat
        </button>
      </aside>
    </section>
  );
}

function ChangeOutline({ box }: { box: Box }) {
  return (
    <span
      className="change-outline"
      aria-hidden="true"
      style={{ left: `${box.x * 100}%`, top: `${box.y * 100}%`, width: `${box.w * 100}%`, height: `${box.h * 100}%` }}
    />
  );
}
