import { useEffect, useRef, useState, type ReactNode } from "react";
import { useLocation } from "react-router-dom";

export const reducedMotion = () =>
  typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/** One observer for the whole app: any element with `data-reveal` fades and
 * rises in when it scrolls into view (`--i` on it staggers siblings). A
 * MutationObserver picks up elements that mount later (tabs, async data).
 * Marked with `data-shown`, not a class: React rewrites className on
 * re-render (e.g. a card becoming "selected"), which hid it again. */
export function useRevealAll() {
  const { pathname } = useLocation();
  useEffect(() => {
    const show = (el: Element) => el.setAttribute("data-shown", "");
    if (reducedMotion() || !("IntersectionObserver" in window)) {
      document.querySelectorAll("[data-reveal]").forEach(show);
      return; // motion.css's reduced-motion block shows anything mounted later
    }
    const io = new IntersectionObserver(
      (entries) => entries.forEach((e) => e.isIntersecting && (show(e.target), io.unobserve(e.target))),
      { rootMargin: "0px 0px -6% 0px", threshold: 0.08 }
    );
    const seen = new WeakSet<Element>(); // per run: StrictMode's second run must observe again
    const scan = () =>
      document.querySelectorAll("[data-reveal]:not([data-shown])").forEach((el) => {
        if (seen.has(el)) return;
        seen.add(el);
        io.observe(el);
      });
    scan();
    const mo = new MutationObserver(scan);
    mo.observe(document.body, { childList: true, subtree: true });
    return () => {
      io.disconnect();
      mo.disconnect();
    };
  }, [pathname]);
}

/** Counts from the previous value to `value` (first time: from 0). Returns
 * the final value straight away under reduced motion. */
export function useCountUp(value: number, durationMs = 900): number {
  const [shown, setShown] = useState(reducedMotion() ? value : 0);
  const from = useRef(reducedMotion() ? value : 0);
  useEffect(() => {
    if (reducedMotion()) {
      setShown(value);
      return;
    }
    const start = performance.now();
    const a = from.current;
    let raf = 0;
    const tick = (t: number) => {
      const k = Math.min(1, (t - start) / durationMs);
      const eased = 1 - Math.pow(1 - k, 3);
      setShown(a + (value - a) * eased);
      if (k < 1) raf = requestAnimationFrame(tick);
      else from.current = value;
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [value, durationMs]);
  return shown;
}

/** Renders a number that counts up; `format` turns it into text (money,
 * fixed decimals). The final, exact value is exposed to screen readers. */
export function CountUp({ value, format, className }: { value: number; format: (n: number) => string; className?: string }) {
  const shown = useCountUp(value);
  return (
    <span className={className} aria-label={format(value)}>
      <span aria-hidden="true">{format(shown)}</span>
    </span>
  );
}

/** Route-level entrance: each page fades in and rises slightly. */
export function PageTransition({ children }: { children: ReactNode }) {
  const { pathname } = useLocation();
  useRevealAll();
  return (
    <div key={pathname} className="page-transition">
      {children}
    </div>
  );
}
