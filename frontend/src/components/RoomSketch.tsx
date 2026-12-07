/** A line drawing of a room corner (sofa, lamp, plant, frame) that draws
 * itself in. Decorative: used for empty states and photo-less covers. */
export function RoomSketch({ className = "empty-illustration", animate = true }: { className?: string; animate?: boolean }) {
  const d = animate ? "draw" : undefined;
  return (
    <svg className={className} viewBox="0 0 320 200" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path className={d} pathLength={1} style={{ ["--i" as string]: 0 }} d="M20 170h280M60 170V40l40-20h180" opacity="0.35" />
      <path className={d} pathLength={1} style={{ ["--i" as string]: 1 }} d="M150 60h56v40h-56z" />
      <path className={d} pathLength={1} style={{ ["--i" as string]: 1 }} d="M160 92l12-14 10 10 8-8 10 12" opacity="0.6" />
      <path className={d} pathLength={1} style={{ ["--i" as string]: 2 }} d="M110 150v-22a10 10 0 0 1 10-10h96a10 10 0 0 1 10 10v22M104 150h128v12H104zM112 162v8M224 162v8" />
      <path className={d} pathLength={1} style={{ ["--i" as string]: 2 }} d="M130 118v-14a8 8 0 0 1 8-8h60a8 8 0 0 1 8 8v14" />
      <path className={d} pathLength={1} style={{ ["--i" as string]: 3 }} d="M262 170v-78M250 92h24l-6-22h-12z" />
      <path className={d} pathLength={1} style={{ ["--i" as string]: 4 }} d="M76 170l4-26h20l4 26M90 144c-14-8-16-26-10-40 8 10 12 22 10 40zm0 0c10-14 24-18 34-14-6 12-18 16-34 14z" />
    </svg>
  );
}
