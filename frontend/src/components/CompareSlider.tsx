import { useEffect, useRef, useState, type KeyboardEvent, type PointerEvent } from "react";
import { reducedMotion } from "../motion/motion";

interface CompareSliderProps {
  before: string;
  after: string;
  beforeAlt: string;
  afterAlt: string;
  beforeLabel?: string;
  afterLabel?: string;
  /** Sweep once on mount to show that it is draggable. */
  intro?: boolean;
  /** Controlled position (0-100), for two sliders kept in sync. */
  position?: number;
  onPositionChange?: (p: number) => void;
  className?: string;
}

/** Draggable before/after comparison of two real images. Keyboard: arrows
 * move 5%, Home/End jump to the ends. Exposed as an ARIA slider. */
export function CompareSlider({
  before, after, beforeAlt, afterAlt, beforeLabel = "Before", afterLabel = "After",
  intro = true, position, onPositionChange, className = "",
}: CompareSliderProps) {
  const [own, setOwn] = useState(50);
  const box = useRef<HTMLDivElement>(null);
  const touched = useRef(false);
  const pos = position ?? own;
  const set = (p: number) => {
    if (!Number.isFinite(p)) return; // zero-width box (hidden, not laid out yet) gives NaN
    touched.current = true; // a key press or drag ends the intro sweep
    const v = Math.max(0, Math.min(100, p));
    setOwn(v);
    onPositionChange?.(v);
  };
  const dragging = useRef(false);
  const [sweeping, setSweeping] = useState(false);

  useEffect(() => {
    if (!intro || reducedMotion() || position !== undefined) return;
    // A gentle one-off sweep: 50 → 72 → 30 → 50.
    const frames = [72, 30, 50];
    let i = 0;
    setSweeping(true);
    const id = window.setInterval(() => {
      if (touched.current || i >= frames.length) {
        window.clearInterval(id);
        setSweeping(false);
        return;
      }
      setOwn(frames[i++]);
    }, 700);
    return () => window.clearInterval(id);
  }, [intro, position]);

  function fromPointer(e: PointerEvent<HTMLDivElement>) {
    const r = box.current!.getBoundingClientRect();
    set(((e.clientX - r.left) / r.width) * 100);
  }

  function onKey(e: KeyboardEvent<HTMLDivElement>) {
    const step = { ArrowLeft: -5, ArrowDown: -5, ArrowRight: 5, ArrowUp: 5, PageDown: -10, PageUp: 10 }[e.key];
    if (step !== undefined) set(pos + step);
    else if (e.key === "Home") set(0);
    else if (e.key === "End") set(100);
    else return;
    e.preventDefault();
  }

  return (
    <div
      ref={box}
      className={`compare-slider${sweeping ? " compare-slider--sweep" : ""} ${className}`}
      style={{ ["--pos" as string]: `${pos}%` }}
      onPointerDown={(e) => {
        if (e.button !== 0) return; // right-click opens the menu, it doesn't drag
        dragging.current = true;
        setSweeping(false);
        e.currentTarget.setPointerCapture(e.pointerId);
        fromPointer(e);
      }}
      onPointerMove={(e) => dragging.current && fromPointer(e)}
      onPointerUp={() => (dragging.current = false)}
      onPointerCancel={() => (dragging.current = false)}
    >
      <img className="compare-slider__img" src={after} alt={afterAlt} draggable={false} decoding="async" />
      <div className="compare-slider__before" aria-hidden="false">
        <img className="compare-slider__img" src={before} alt={beforeAlt} draggable={false} decoding="async" />
      </div>
      <span className="compare-slider__tag compare-slider__tag--before">{beforeLabel}</span>
      <span className="compare-slider__tag compare-slider__tag--after">{afterLabel}</span>
      <div
        className="compare-slider__handle"
        role="slider"
        tabIndex={0}
        aria-label={`Drag to compare ${beforeLabel.toLowerCase()} and ${afterLabel.toLowerCase()}`}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={Math.round(pos)}
        aria-valuetext={`${Math.round(pos)}% ${beforeLabel.toLowerCase()}`}
        onKeyDown={onKey}
      >
        <span className="compare-slider__knob" aria-hidden="true">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
            <path d="M9 6l-6 6 6 6M15 6l6 6-6 6" />
          </svg>
        </span>
      </div>
    </div>
  );
}
