import { useEffect, useRef } from "react";

/**
 * Renders the server-generated floor-plan SVG (ai/visualization/floorplan.py)
 * directly — safe because the backend HTML-escapes every label it embeds
 * (catalog item names, all from our own seeded data, never raw user text)
 * before building the SVG string. This is the one visualization guaranteed
 * to be available regardless of any generative-image provider's status
 * (decisions D001/D003).
 *
 * `animate`: the plan assembles itself, shape by shape, in drawing order.
 */
export function FloorPlanView({ svg, animate = false }: { svg: string; animate?: boolean }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!animate || !ref.current) return;
    ref.current.querySelectorAll("svg rect, svg text, svg line, svg path").forEach((el, i) => {
      (el as SVGElement).style.setProperty("--d", String(Math.min(i * 22, 1400)));
    });
  }, [svg, animate]);
  return (
    <div
      ref={ref}
      className={`floorplan-view${animate ? " floorplan-view--animate" : ""}`}
      dangerouslySetInnerHTML={{ __html: svg }}
    />
  );
}
