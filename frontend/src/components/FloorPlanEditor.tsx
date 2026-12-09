import { useRef, useState } from "react";
import { api } from "../api/client";
import type { Layout, LayoutObject, RoomGeometry } from "../api/types";
import { Icon } from "./Icon";

/**
 * Interactive counterpart to FloorPlanView's static server-rendered SVG.
 * Mirrors ai/visualization/floorplan.py's exact coordinate convention
 * (margin = max(width,length)*0.08, room origin at (margin, margin), and
 * crucially NO y-axis flip — item.y_cm maps directly to oy + y_cm, same as
 * the server) so dragged items land exactly where the static floor plan
 * would draw them. This is a from-scratch render of the same `room` +
 * `objects` data, not a reinterpretation of the server's SVG string — the
 * backend doesn't expose door/window geometry any other way (see PLAN.md).
 *
 * Every move is persisted immediately (PUT /layouts/<id>) and the real,
 * recomputed hard-constraint results come back from the server — nothing
 * here guesses whether a move is valid; it only displays what the backend
 * (the same checker the optimiser itself uses) reports.
 */

const CATEGORY_COLORS: Record<string, [string, string]> = {
  sofa: ["#d9c2a8", "#8a6a45"],
  bed: ["#e0b8b0", "#a06a5c"],
  chair: ["#c9d9c2", "#5f7a52"],
  table: ["#c2d6e0", "#4d7189"],
  cabinet: ["#d3c7e0", "#6f5490"],
  shelf: ["#e0d6b8", "#8a7434"],
  lighting: ["#f0e2a8", "#a68f2e"],
  rug: ["#cfe3d8", "#4c8067"],
  curtain: ["#e0c2d6", "#8a4d70"],
  decor: ["#c2e0d9", "#4d8a74"],
};
const EXISTING_COLOR: [string, string] = ["#d8cfc0", "#8a7d64"];
const NEW_COLOR: [string, string] = ["#cfe3d8", "#4c8067"];

function footprint(obj: { width_cm: number; depth_cm: number; rotation_deg: number }): [number, number] {
  return obj.rotation_deg === 90 || obj.rotation_deg === 270 ? [obj.depth_cm, obj.width_cm] : [obj.width_cm, obj.depth_cm];
}

/** Same convention as floorplan.py's `_opening_segment` — x0,y0,x1,y1 in room-local cm, no flip. */
function openingSegment(room: RoomGeometry, o: RoomGeometry["openings"][number]): [number, number, number, number] {
  if (o.wall === "south") return [o.position_cm, 0, o.position_cm + o.width_cm, 0];
  if (o.wall === "north") return [o.position_cm, room.length_cm, o.position_cm + o.width_cm, room.length_cm];
  if (o.wall === "west") return [0, o.position_cm, 0, o.position_cm + o.width_cm];
  return [room.width_cm, o.position_cm, room.width_cm, o.position_cm + o.width_cm];
}

const CONSTRAINT_LABELS: Record<string, string> = {
  no_overlap: "No overlap",
  within_bounds: "Stays in bounds",
  door_clear: "Door swing clear",
  window_not_blocked: "Window not blocked",
  all_items_reachable: "Every item reachable",
};

interface Props {
  sessionId: number;
  layout: Layout;
  onUpdated: (layout: Layout) => void;
}

export function FloorPlanEditor({ sessionId, layout, onUpdated }: Props) {
  const room = layout.room;
  const svgRef = useRef<SVGSVGElement | null>(null);
  const dragId = useRef<number | null>(null);
  // A browser fires a native "click" after any mousedown+mouseup on the same
  // element, even when a drag happened in between — without this, every drag
  // also fired rotate()'s PUT, which raced the drag's own PUT and (since it
  // reads the pre-drag row and writes the whole row back) silently reverted
  // the position change. Found live: the editor appeared to just not work.
  const didDrag = useRef(false);
  const [dragPos, setDragPos] = useState<{ id: number; x: number; y: number } | null>(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!room) {
    return <p className="wizard-step__hint">Room geometry isn't available for manual editing on this design.</p>;
  }

  const margin = Math.max(room.width_cm, room.length_cm) * 0.08;
  const viewW = room.width_cm + 2 * margin;
  const viewH = room.length_cm + 2 * margin;
  const ox = margin;
  const oy = margin;

  function clientToRoom(clientX: number, clientY: number): [number, number] {
    const svg = svgRef.current!;
    const rect = svg.getBoundingClientRect();
    const scale = viewW / rect.width;
    return [(clientX - rect.left) * scale - ox, (clientY - rect.top) * scale - oy];
  }

  async function persist(objectId: number, patch: { x_cm?: number; y_cm?: number; rotation_deg?: number }) {
    setSaving(true);
    setError(null);
    try {
      const res = await api.put<{ layout: Layout }>(`/api/sessions/${sessionId}/layouts/${layout.id}`, {
        objects: [{ id: objectId, ...patch }],
      });
      onUpdated(res.layout);
    } catch {
      setError("Could not save that change. Please try again.");
    } finally {
      setSaving(false);
    }
  }

  function handlePointerMove(e: React.PointerEvent) {
    if (dragId.current == null) return;
    didDrag.current = true;
    const [x, y] = clientToRoom(e.clientX, e.clientY);
    setDragPos({ id: dragId.current, x, y });
  }

  function handlePointerUp() {
    if (dragId.current == null) return;
    const id = dragId.current;
    const pos = dragPos;
    dragId.current = null;
    setDragPos(null);
    if (pos) {
      persist(id, {
        x_cm: Math.min(Math.max(pos.x, 0), room!.width_cm),
        y_cm: Math.min(Math.max(pos.y, 0), room!.length_cm),
      });
    }
  }

  function rotate(obj: LayoutObject) {
    const next = { 0: 90, 90: 180, 180: 270, 270: 0 }[obj.rotation_deg as 0 | 90 | 180 | 270] ?? 0;
    persist(obj.id, { rotation_deg: next });
  }

  const constraints = layout.constraints_satisfied as Record<string, boolean>;
  const anyFailed = Object.values(constraints).some((ok) => !ok);

  return (
    <div className="floorplan-editor">
      <p className="wizard-step__hint">
        Drag a recommended item to move it. Click it to rotate 90°. With the keyboard: Tab to an item, arrow keys
        move it 10 cm, Enter or R rotates it.
      </p>
      {error && <div className="auth-form__error" role="alert">{error}</div>}
      <div
        className={`floorplan-editor__banner ${anyFailed ? "floorplan-editor__banner--fail" : "floorplan-editor__banner--ok"}`}
      >
        <Icon name={anyFailed ? "alert" : "check"} size={16} />
        <div>
          {anyFailed ? "This arrangement breaks a placement rule:" : "This arrangement passes every placement rule."}
          {anyFailed && (
            <ul>
              {Object.entries(constraints)
                .filter(([, ok]) => !ok)
                .map(([key]) => (
                  <li key={key}>{CONSTRAINT_LABELS[key] ?? key}</li>
                ))}
            </ul>
          )}
        </div>
      </div>
      <svg
        ref={svgRef}
        viewBox={`0 0 ${viewW} ${viewH}`}
        className="floorplan-editor__svg"
        onPointerMove={handlePointerMove}
        onPointerUp={handlePointerUp}
        onPointerLeave={handlePointerUp}
      >
        <rect x={0} y={0} width={viewW} height={viewH} fill="#faf8f5" />
        <rect x={ox} y={oy} width={room.width_cm} height={room.length_cm} fill="#ffffff" stroke="#2a2622" strokeWidth={4} />
        {room.openings.map((o, i) => {
          const [x0, y0, x1, y1] = openingSegment(room, o);
          return (
            <line
              key={i}
              x1={ox + x0}
              y1={oy + y0}
              x2={ox + x1}
              y2={oy + y1}
              stroke={o.kind === "door" ? "#b5794a" : "#5b8fb0"}
              strokeWidth={8}
              strokeLinecap="round"
            />
          );
        })}
        {layout.objects.map((obj) => {
          const live = dragPos && dragPos.id === obj.id ? dragPos : { x: obj.x_cm, y: obj.y_cm };
          const [w, d] = footprint(obj);
          const x0 = ox + live.x - w / 2;
          const y0 = oy + live.y - d / 2;
          const [fill, stroke] = obj.is_existing
            ? EXISTING_COLOR
            : CATEGORY_COLORS[obj.category ?? ""] ?? NEW_COLOR;
          // Not while a save is in flight: two overlapping PUTs each write the
          // whole row, so the slower one would undo the other.
          const draggable = !obj.is_existing && !saving;
          const move = (dx: number, dy: number) =>
            persist(obj.id, {
              x_cm: Math.min(Math.max(obj.x_cm + dx, 0), room.width_cm),
              y_cm: Math.min(Math.max(obj.y_cm + dy, 0), room.length_cm),
            });
          return (
            <g
              key={obj.id}
              onPointerDown={(e) => {
                if (!draggable) return;
                didDrag.current = false;
                (e.target as Element).setPointerCapture(e.pointerId);
                dragId.current = obj.id;
              }}
              onClick={() => draggable && !didDrag.current && rotate(obj)}
              tabIndex={obj.is_existing ? undefined : 0}
              role={obj.is_existing ? undefined : "button"}
              aria-label={obj.is_existing ? undefined : `${obj.label}, at ${Math.round(obj.x_cm)} by ${Math.round(obj.y_cm)} cm, rotated ${obj.rotation_deg}°`}
              onKeyDown={(e) => {
                const d = { ArrowLeft: [-10, 0], ArrowRight: [10, 0], ArrowUp: [0, -10], ArrowDown: [0, 10] }[e.key];
                if (!d && e.key !== "Enter" && e.key !== " " && e.key.toLowerCase() !== "r") return;
                e.preventDefault();
                if (!draggable) return;
                if (d) move(d[0], d[1]);
                else rotate(obj);
              }}
              style={{ cursor: obj.is_existing ? "default" : saving ? "progress" : "grab" }}
            >
              <rect x={x0} y={y0} width={w} height={d} fill={fill} stroke={stroke} strokeWidth={2} rx={4} />
              <text x={ox + live.x} y={oy + live.y} textAnchor="middle" dominantBaseline="middle" fontSize={14}>
                {obj.label}
              </text>
            </g>
          );
        })}
      </svg>
      {saving && <p className="wizard-step__hint">Saving…</p>}
    </div>
  );
}
