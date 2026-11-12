import { useState } from "react";
import type { DetectedObjectFinding, DetectedObjects } from "../api/types";

/** Several detections of one kind (six chairs) each report the same overlap;
 * show the sentence once with its count instead of repeating it. */
function uniqueFindings(findings: DetectedObjectFinding[]) {
  const seen = new Map<string, { finding: DetectedObjectFinding; count: number }>();
  for (const finding of findings) {
    const entry = seen.get(finding.message);
    if (entry) entry.count += 1;
    else seen.set(finding.message, { finding, count: 1 });
  }
  return [...seen.values()];
}
import { ConfirmGeometryForm } from "./ConfirmGeometryForm";
import { Icon } from "./Icon";

interface DetectedObjectsPanelProps {
  detected: DetectedObjects;
  // Photos of this room analysed together (2026-11-11 multi-photo rooms).
  photoCount?: number;
  // Only provided from the results page (DesignDetailPage) — the
  // 2026-09-08 "optional, from the results page" decision deliberately
  // keeps this out of the upload wizard, where there's no generated design
  // yet to regenerate around a confirmed item.
  sessionId?: number;
  roomWidthCm?: number | null;
  roomLengthCm?: number | null;
  onGeometryConfirmed?: () => void;
}

/**
 * Display for FR-2/Report Issue R-07's real CV output (2026-09-08 batch):
 * pretrained YOLO furniture detection + pretrained ADE20K architectural
 * segmentation for a genuine photo, or a sample room's labeled fixture
 * ground truth — both already unified into one shape by the backend
 * (backend/api/design.py's `_detected_objects_dict`). Confident furniture
 * detections reduce the room's estimated free space for recommendations
 * ("area-only reservation", PLAN.md); a user can additionally CONFIRM a
 * detection's real geometry (width/depth/height + a clicked position) to
 * turn it into an actually positioned existing object — the one path by
 * which this ever happens, since nothing is fabricated from the pixel bbox.
 */
export function DetectedObjectsPanel({
  detected, photoCount = 1, sessionId, roomWidthCm, roomLengthCm, onGeometryConfirmed,
}: DetectedObjectsPanelProps) {
  const [confirmingId, setConfirmingId] = useState<number | null>(null);
  const canConfirmGeometry = Boolean(sessionId && roomWidthCm && roomLengthCm && onGeometryConfirmed);
  const heading = photoCount > 1 ? `What we found in your ${photoCount} photos` : "What we found in your photo";

  if (detected.furniture.length === 0 && detected.architectural.length === 0 && detected.findings.length === 0) {
    return (
      <div className="detected-objects-panel">
        <h3><Icon name="layers" size={18} />{heading}</h3>
        <p className="wizard-step__hint">Nothing was detected with enough confidence to report.</p>
      </div>
    );
  }

  return (
    <div className="detected-objects-panel">
      <h3><Icon name="layers" size={18} />{heading}</h3>
      {photoCount > 1 && (
        <p className="wizard-step__hint">
          Style and free space combine all {photoCount} photos; a piece seen from two angles counts once. Items marked
          with a photo number were only seen in that extra photo. Doors and windows come from your main photo.
        </p>
      )}
      {detected.source === "fixture_ground_truth" && (
        <p className="wizard-step__hint">Sample room: these are its labelled contents, not a live detection.</p>
      )}
      {detected.furniture.length > 0 && (
        <div className="detected-objects-panel__group">
          <p className="detected-objects-panel__label">Furniture</p>
          {detected.furniture.map((item) => (
            <span key={item.id} className={`detected-objects-panel__tag${item.confirmed ? " detected-objects-panel__tag--placed" : ""}`}>
              {item.label} <span className="num">{Math.round(item.confidence * 100)}%</span>
              {item.photo && <span className="detected-objects-panel__photo">photo {item.photo}</span>}
              {item.confirmed && (
                <>
                  <Icon name="check" size={14} />
                  <span>placed</span>
                </>
              )}
              {canConfirmGeometry && item.can_confirm_geometry && !item.confirmed && (
                <button
                  type="button"
                  className="detected-objects-panel__confirm-button button-secondary"
                  onClick={() => setConfirmingId(item.id)}
                  aria-label={`Add real dimensions for ${item.label}`}
                >
                  Add real size
                </button>
              )}
            </span>
          ))}
        </div>
      )}
      {detected.architectural.length > 0 && (
        <div className="detected-objects-panel__group">
          <p className="detected-objects-panel__label">Architecture</p>
          {detected.architectural.map((item, i) => (
            <span key={i} className="detected-objects-panel__tag">
              {item.label} <span className="num">{Math.round(item.confidence * 100)}%</span>
            </span>
          ))}
        </div>
      )}
      {detected.findings.length > 0 && (
        <ul className="detected-objects-panel__findings">
          {uniqueFindings(detected.findings).map(({ finding, count }) => (
            <li key={finding.message} className={`detected-objects-panel__finding detected-objects-panel__finding--${finding.severity}`}>
              <Icon name="alert" size={16} />
              <span>
                {finding.message}
                {count > 1 && <span className="num"> ({count} detections)</span>}
              </span>
            </li>
          ))}
        </ul>
      )}
      <p className="wizard-step__hint">
        Confident furniture detections reduce the estimated free space used when choosing what to recommend.
        {canConfirmGeometry
          ? " Confirm an item's real size and position above to place it in the layout for real."
          : " Nothing here is placed at a specific spot in your layout, since photos alone can't measure that."}
      </p>

      {canConfirmGeometry && confirmingId !== null && (
        <ConfirmGeometryForm
          sessionId={sessionId!}
          item={detected.furniture.find((f) => f.id === confirmingId)!}
          roomWidthCm={roomWidthCm!}
          roomLengthCm={roomLengthCm!}
          onCancel={() => setConfirmingId(null)}
          onConfirmed={() => {
            setConfirmingId(null);
            onGeometryConfirmed!();
          }}
        />
      )}
    </div>
  );
}
