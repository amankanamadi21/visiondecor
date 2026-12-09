import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, API_BASE, ApiError } from "../api/client";
import { RecommendationCard } from "../components/RecommendationCard";
import { BudgetVariants, ShoppingList } from "../components/ShoppingList";
import { FloorPlanView } from "../components/FloorPlanView";
import { FloorPlanEditor } from "../components/FloorPlanEditor";
import { FeedbackBox } from "../components/FeedbackBox";
import { DetectedObjectsPanel } from "../components/DetectedObjectsPanel";
import { JobProgress } from "../components/JobProgress";
import { Skeleton } from "../components/Skeleton";
import { Icon, type IconName } from "../components/Icon";
import { DesignHero } from "../components/DesignHero";
import { useToast } from "../components/Toast";
import { CountUp } from "../motion/motion";
import { STATUS_LABEL, formatMoney, roomLabel } from "../components/roomTypes";
import type { DesignSession, Job, Layout, Recommendation, StyleResult } from "../api/types";

type Tab = "recommendations" | "shopping" | "layout" | "feedback";
const TABS: { key: Tab; label: string; icon: IconName }[] = [
  { key: "recommendations", label: "Recommendations", icon: "sparkle" },
  { key: "shopping", label: "Shopping list", icon: "cart" },
  { key: "layout", label: "Layout", icon: "grid" },
  { key: "feedback", label: "Feedback", icon: "chat" },
];

type LayoutScoreKey = "space_utilization" | "accessibility" | "movement_flow" | "visual_balance" | "functionality";
const CONSTRAINT_LABELS: Record<string, string> = {
  no_overlap: "No overlap",
  within_bounds: "Inside the walls",
  door_clear: "Door swing clear",
  window_not_blocked: "Window not blocked",
  all_items_reachable: "Every item reachable",
};

const LAYOUT_SCORE_ITEMS: { key: LayoutScoreKey; label: string }[] = [
  { key: "space_utilization", label: "Space utilization" },
  { key: "accessibility", label: "Accessibility" },
  { key: "movement_flow", label: "Movement flow" },
  { key: "visual_balance", label: "Visual balance" },
  { key: "functionality", label: "Functionality" },
];

export function DesignDetailPage() {
  const { id } = useParams();
  const sessionId = Number(id);
  const [session, setSession] = useState<DesignSession | null>(null);
  const [recommendation, setRecommendation] = useState<Recommendation | null>(null);
  const [layout, setLayout] = useState<Layout | null>(null);
  const [styleResult, setStyleResult] = useState<StyleResult | null>(null);
  const [notFound, setNotFound] = useState(false);
  const [regeneratingJobId, setRegeneratingJobId] = useState<number | null>(null);
  const [retryingVisualizationJobId, setRetryingVisualizationJobId] = useState<number | null>(null);
  const [retryVisualizationError, setRetryVisualizationError] = useState<string | null>(null);
  const [startingRetry, setStartingRetry] = useState(false);
  const [editingLayout, setEditingLayout] = useState(false);
  const [downloadingReport, setDownloadingReport] = useState(false);
  const [reportError, setReportError] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<Tab>("recommendations");
  const toast = useToast();

  function openChat() {
    setActiveTab("feedback");
    requestAnimationFrame(() => document.getElementById("tab-feedback")?.scrollIntoView({ behavior: "smooth", block: "start" }));
  }

  const load = useCallback(async () => {
    let sessionRes: { session: DesignSession };
    try {
      sessionRes = await api.get<{ session: DesignSession }>(`/api/sessions/${sessionId}`);
    } catch {
      setNotFound(true);
      return;
    }
    setSession(sessionRes.session);
    // The design exists: a failure from here on is a load error, not "not found"
    // (which would wipe the whole page after, say, a refine's reload).
    if (sessionRes.session.status === "ready") {
      try {
        const [recRes, layoutRes] = await Promise.all([
          api.get<{ recommendation: Recommendation }>(`/api/sessions/${sessionId}/recommendation`),
          api.get<{ layout: Layout }>(`/api/sessions/${sessionId}/layout`),
        ]);
        setRecommendation(recRes.recommendation);
        setLayout(layoutRes.layout);
      } catch {
        toast("Could not load this design's results. Refresh to try again.", "error");
      }
    }
    try {
      setStyleResult(await api.get<StyleResult>(`/api/sessions/${sessionId}/style`));
    } catch {
      // No style/detection result yet (e.g. an older session) — not fatal.
    }
  }, [sessionId, toast]);

  useEffect(() => {
    load();
  }, [load]);

  /** A confirmed detection genuinely changes the room model (a real
   * positioned existing object, or a recomputed free_space_ratio) — so it's
   * regenerated the same way a feedback-driven refinement is, just without
   * needing the user to type anything. */
  async function handleGeometryConfirmed() {
    try {
      const res = await api.post<{ job_id: number }>(`/api/sessions/${sessionId}/generate`);
      setRegeneratingJobId(res.job_id);
    } catch (err) {
      toast(err instanceof ApiError ? err.message : "Saved, but the design could not be regenerated.", "error");
    }
  }

  function handleRegenerateError(job: Job) {
    setRegeneratingJobId(null);
    toast(job.error_message ?? "Regenerating the design failed.", "error");
  }

  function handleRegenerateDone(_job: Job) {
    setRegeneratingJobId(null);
    load();
  }

  /** "I don't like this image, try again" — a manual, user-requested retry
   * distinct from feedback: it only re-rolls the visualization (from the
   * original photo, bypassing the render cache on the backend), never
   * touches recommendations or layout. */
  async function handleRetryVisualization() {
    setRetryVisualizationError(null);
    setStartingRetry(true);
    try {
      const res = await api.post<{ job_id: number }>(`/api/sessions/${sessionId}/visualization/regenerate`);
      setRetryingVisualizationJobId(res.job_id);
    } catch (err) {
      setRetryVisualizationError(err instanceof ApiError ? err.message : "Could not start a new render attempt.");
    } finally {
      setStartingRetry(false);
    }
  }

  function handleRetryVisualizationDone(_job: Job) {
    setRetryingVisualizationJobId(null);
    load();
  }

  function handleRetryVisualizationError(job: Job) {
    setRetryingVisualizationJobId(null);
    setRetryVisualizationError(job.error_message ?? "Could not generate a new render attempt.");
  }

  /** A real downloadable file (unlike the old window.print() path) — fetched
   * with credentials so the httpOnly auth cookie is sent, then handed to the
   * browser as a blob download rather than navigated to directly, so a
   * failure (e.g. session expired) surfaces as an error message instead of
   * silently opening a blank/broken tab. */
  async function handleDownloadReport() {
    setDownloadingReport(true);
    setReportError(null);
    try {
      const res = await fetch(`${API_BASE}/api/sessions/${sessionId}/report.pdf`, { credentials: "include" });
      if (!res.ok) throw new Error("Could not generate the report.");
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = `visiondecor-design-${sessionId}.pdf`;
      link.click();
      URL.revokeObjectURL(url);
      toast("PDF report downloaded.");
    } catch {
      setReportError("Could not download the report. Please try again.");
    } finally {
      setDownloadingReport(false);
    }
  }

  function handleTabKey(e: React.KeyboardEvent<HTMLButtonElement>) {
    if (e.key !== "ArrowRight" && e.key !== "ArrowLeft" && e.key !== "Home" && e.key !== "End") return;
    e.preventDefault();
    const keys = TABS.map((t) => t.key);
    const i = keys.indexOf(activeTab);
    const next =
      e.key === "Home" ? 0 : e.key === "End" ? keys.length - 1 : (i + (e.key === "ArrowRight" ? 1 : -1) + keys.length) % keys.length;
    setActiveTab(keys[next]);
    document.getElementById(`tab-${keys[next]}`)?.focus();
  }

  if (notFound) {
    return (
      <div className="design-detail-page">
        <div className="empty-state">
          <div className="empty-state__icon">
            <Icon name="alert" size={26} />
          </div>
          <h2>This design could not be found</h2>
          <p>It may have been deleted, or it belongs to another account.</p>
          <Link to="/dashboard" className="button-primary">
            <Icon name="arrow-left" size={16} />
            Back to your designs
          </Link>
        </div>
      </div>
    );
  }

  if (!session) {
    return (
      <div className="design-detail-page" aria-busy="true">
        <Skeleton className="skeleton--title" />
        <Skeleton className="skeleton--line" />
        <Skeleton className="skeleton--block" />
        <Skeleton className="skeleton--block" />
      </div>
    );
  }

  const isSampleRoom = recommendation?.is_sample_room ?? layout?.is_sample_room ?? false;
  // /samples/... is a frontend-relative static asset (same origin, no
  // prefix needed); /api/... is backend-relative and needs API_BASE.
  const originalPhotoUrl = styleResult?.original_photo_url;
  const originalPhotoSrc = originalPhotoUrl
    ? originalPhotoUrl.startsWith("/api/")
      ? `${API_BASE}${originalPhotoUrl}`
      : originalPhotoUrl
    : null;
  // image_url is backend-relative (e.g. /api/sessions/.../image): the dev
  // server (5173) and Flask (5000) are different origins, so it needs API_BASE.
  const vizSrc = layout?.visualization ? `${API_BASE}${layout.visualization.image_url}` : null;
  const beforeLabel = isSampleRoom ? "Sample room photo" : "Your photo";
  const title = session.title ?? `${roomLabel(session.room_type)} design`;

  return (
    <div className="design-detail-page">
      <div className="design-detail-page__toolbar design-detail-page__no-print">
        <Link to="/dashboard" className="link-back">
          <Icon name="arrow-left" size={16} />
          Your designs
        </Link>
      </div>

      <div className="detail-head">
        <div>
          <span className="eyebrow eyebrow--accent">{session.preferred_style ? `${session.preferred_style} · ` : ""}{roomLabel(session.room_type)}</span>
          <h1>{title}</h1>
          <div className="detail-head__meta">
            <span className={`badge badge--${session.status}`}>{STATUS_LABEL[session.status]}</span>
            {session.preferred_style && <span className="badge badge--plain">{session.preferred_style}</span>}
            {session.budget != null && (
              <span className="badge badge--plain num">Budget {formatMoney(session.currency, session.budget)}</span>
            )}
          </div>
        </div>
        {session.status === "ready" && (
          <div className="page-head__actions design-detail-page__no-print">
            <button type="button" className="button-secondary" onClick={handleDownloadReport} disabled={downloadingReport}>
              <Icon name="download" size={16} />
              {downloadingReport ? "Preparing report…" : "Download PDF report"}
            </button>
          </div>
        )}
      </div>
      {reportError && (
        <div className="auth-form__error design-detail-page__no-print" role="alert">
          <Icon name="alert" size={16} />
          {reportError}
        </div>
      )}

      {session.status === "ready" && recommendation && (
        <DesignHero
          layout={layout}
          recommendation={recommendation}
          currency={session.currency}
          originalSrc={originalPhotoSrc}
          vizSrc={vizSrc}
          beforeLabel={beforeLabel}
          onRefine={openChat}
        />
      )}

      {isSampleRoom && (
        <div className="sample-room-badge">
          <Icon name="info" size={16} />
          <span>Sample room: this design used labelled demo data, not a real analysed photo (decision D022).</span>
        </div>
      )}

      {!isSampleRoom && recommendation && (
        <div className="sample-room-badge">
          <Icon name="info" size={16} />
          <span>
            Real photo with dimensions you entered (decision D004). Style recognition and furniture detection are
            both real. Confident detections reduced the estimated free space, but nothing detected is placed at an
            exact spot: one photo can't measure positions.
          </span>
        </div>
      )}

      {styleResult && (
        <DetectedObjectsPanel
          detected={styleResult.detected_objects}
          photoCount={styleResult.photo_count}
          sessionId={sessionId}
          roomWidthCm={styleResult.room_width_cm}
          roomLengthCm={styleResult.room_length_cm}
          onGeometryConfirmed={handleGeometryConfirmed}
        />
      )}

      {regeneratingJobId !== null && (
        <div className="surface" style={{ padding: 24, margin: "16px 0" }}>
          <p>Regenerating this design around the confirmed item…</p>
          <JobProgress jobId={regeneratingJobId} onDone={handleRegenerateDone} onError={handleRegenerateError} />
        </div>
      )}

      {session.status !== "ready" && (
        <div className="empty-state" style={{ marginTop: 24 }}>
          <div className="empty-state__icon">
            <Icon name="layers" size={26} />
          </div>
          <h2>No design generated yet</h2>
          <p>This session stopped before recommendations were generated.</p>
          <Link to="/designs/new" className="button-primary">
            <Icon name="plus" size={16} />
            Start a new design
          </Link>
        </div>
      )}

      {session.status === "ready" && recommendation && (
        <>
          <div className="tabs design-detail-page__no-print" role="tablist" aria-label="Design sections">
            {TABS.map(({ key, label, icon }) => (
              <button
                key={key}
                id={`tab-${key}`}
                type="button"
                role="tab"
                aria-selected={activeTab === key}
                aria-controls={`panel-${key}`}
                tabIndex={activeTab === key ? 0 : -1}
                className={`tabs__tab${activeTab === key ? " tabs__tab--active" : ""}`}
                onClick={() => setActiveTab(key)}
                onKeyDown={handleTabKey}
              >
                <Icon name={icon} size={16} />
                {label}
              </button>
            ))}
          </div>

          {activeTab === "recommendations" && (
            <section id="panel-recommendations" role="tabpanel" aria-labelledby="tab-recommendations" className="design-detail-page__panel">
              <div className="stat-row">
                <div className="stat" data-reveal>
                  <div className="stat__label">Total cost</div>
                  <CountUp className="stat__value num" value={recommendation.total_cost} format={(n) => formatMoney(session.currency, Math.round(n))} />
                  <div className="stat__sub">
                    of <span className="num">{formatMoney(session.currency, recommendation.budget)}</span> budget
                  </div>
                </div>
                <div className="stat" data-reveal>
                  <div className="stat__label">Budget</div>
                  <div className={`stat__value ${recommendation.within_budget ? "within-budget" : "over-budget"}`}>
                    {recommendation.within_budget ? "Within budget" : "Over budget"}
                  </div>
                  <div className="stat__sub">
                    {recommendation.within_budget
                      ? <><span className="num">{formatMoney(session.currency, recommendation.budget - recommendation.total_cost)}</span> left</>
                      : <><span className="num">{formatMoney(session.currency, recommendation.total_cost - recommendation.budget)}</span> over</>}
                  </div>
                </div>
                <div className="stat" data-reveal>
                  <div className="stat__label">Iteration</div>
                  <div className="stat__value num">{recommendation.iteration}</div>
                  <div className="stat__sub">
                    {recommendation.iteration > 1 ? (
                      <Link to={`/designs/${sessionId}/compare`} className="design-detail-page__no-print">
                        Compare with an earlier one
                      </Link>
                    ) : (
                      "Refine it in the Feedback tab"
                    )}
                  </div>
                </div>
              </div>
              <h2 className="visually-hidden">Recommendations</h2>
              <div className="recommendation-list">
                {recommendation.items.map((item, i) => (
                  <RecommendationCard key={item.id} item={item} index={i} />
                ))}
              </div>
            </section>
          )}

          {activeTab === "shopping" && (
            <section id="panel-shopping" role="tabpanel" aria-labelledby="tab-shopping" className="design-detail-page__panel">
              <h2 className="visually-hidden">Shopping list</h2>
              <ShoppingList recommendation={recommendation} currency={session.currency} title={title} />
              <BudgetVariants sessionId={sessionId} currency={session.currency} onApplied={load} />
            </section>
          )}

          {activeTab === "layout" && layout && (
            <section id="panel-layout" role="tabpanel" aria-labelledby="tab-layout" className="design-detail-page__panel">
              <h2 className="visually-hidden">Layout</h2>
              <div className="layout-grid">
                <div className="floorplan-frame">
                  <div className="floorplan-frame__head">
                    <h3>Floor plan</h3>
                    {layout.room && (
                      <button
                        type="button"
                        className="floorplan-editor__toggle button-secondary design-detail-page__no-print"
                        onClick={() => setEditingLayout((v) => !v)}
                        aria-pressed={editingLayout}
                      >
                        {editingLayout ? "Done editing" : "Adjust manually"}
                      </button>
                    )}
                  </div>
                  {editingLayout && layout.room ? (
                    <FloorPlanEditor sessionId={sessionId} layout={layout} onUpdated={setLayout} />
                  ) : (
                    layout.floorplan_svg && <FloorPlanView svg={layout.floorplan_svg} animate />
                  )}
                </div>

                <div className="layout-side">
                  <div className="layout-score">
                    <span className="stat__label">Layout score</span>
                    <CountUp className="layout-score__value display-num" value={layout.layout_score} format={(n) => n.toFixed(3)} />
                    <span className="stat__sub">
                      {layout.algorithm.replace(/_/g, " ")}, <span className="num">{layout.iterations}</span> iterations
                    </span>
                    <div className="layout-score-breakdown">
                      {LAYOUT_SCORE_ITEMS.map(({ key, label }) => {
                        const value = layout.score_breakdown[key] ?? 0;
                        return (
                          <div key={key} className="score-bar">
                            <span>{label}</span>
                            <div className="score-bar__track" role="meter" aria-label={label} aria-valuemin={0} aria-valuemax={1} aria-valuenow={value}>
                              <div className="score-bar__fill" style={{ width: `${value * 100}%` }} />
                            </div>
                            <span className="score-bar__value">{value.toFixed(2)}</span>
                          </div>
                        );
                      })}
                    </div>
                  </div>
                  <ul className="constraints-list" aria-label="Placement checks">
                    {Object.entries(layout.constraints_satisfied).map(([key, ok]) => (
                      <li key={key} className={ok ? "constraint-ok" : "constraint-fail"}>
                        <Icon name={ok ? "check" : "x"} size={16} />
                        {CONSTRAINT_LABELS[key] ?? key.replace(/_/g, " ")}
                        <span className="visually-hidden">{ok ? " (passed)" : " (not satisfied)"}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              </div>

              <div className="viz-section">
                <div className="viz-section__head">
                  <div>
                    <h3>Before and after</h3>
                    <p>{vizSrc ? "Your room as photographed, and redesigned." : "Your room as photographed."}</p>
                  </div>
                  {(layout.visualization || originalPhotoSrc) && (
                    <div className="design-detail-page__no-print">
                      {retryingVisualizationJobId !== null ? (
                        <div style={{ minWidth: 260 }}>
                          <JobProgress
                            jobId={retryingVisualizationJobId}
                            onDone={handleRetryVisualizationDone}
                            onError={handleRetryVisualizationError}
                          />
                        </div>
                      ) : (
                        <button type="button" className="button-secondary" onClick={handleRetryVisualization} disabled={startingRetry}>
                          <Icon name={layout.visualization ? "refresh" : "image"} size={16} />
                          {layout.visualization ? "Try another image" : "Create image"}
                        </button>
                      )}
                    </div>
                  )}
                </div>
                {retryVisualizationError && (
                  <div className="auth-form__error" role="alert">
                    <Icon name="alert" size={16} />
                    {retryVisualizationError}
                  </div>
                )}

                {(originalPhotoSrc || vizSrc) && (
                  <div className="before-after">
                    {originalPhotoSrc && (
                      <figure className="before-after__panel">
                        <figcaption>Before</figcaption>
                        <img src={originalPhotoSrc} alt={`${beforeLabel}, before the redesign`} />
                      </figure>
                    )}
                    {vizSrc && (
                      <figure className="before-after__panel">
                        <figcaption>After</figcaption>
                        <img src={vizSrc} alt="The room after the redesign" />
                      </figure>
                    )}
                  </div>
                )}

                {layout.visualization ? (
                  <div className="wizard-step__honesty-note">
                    <Icon name="info" size={16} />
                    <span>
                      {layout.visualization.provider.endsWith("(masked)")
                        ? "This is your room photo, edited in place. Wherever the new image still matches your room, the pixels are your original photo's own; only what the new furniture changed was repainted. The new pieces, and anything right around them, are an artistic impression; the floor plan is the exact record."
                        : layout.visualization.structure_preserving
                        ? "This image edits your actual room photo and passed an automatic structural-similarity check, so its walls, windows and doors closely match. It is still an artistic impression; the floor plan is the exact record."
                        : layout.visualization.structure_similarity !== null
                          ? "This image edits your actual room photo, but it came out too different from your room to call its structure preserved. Treat it as a loose impression only; the floor plan is the exact record."
                          : `This image was generated by ${layout.visualization.provider}, which does not edit your photo, so it may not match your room's walls, windows or doors. The floor plan is the exact record.`}
                    </span>
                  </div>
                ) : (
                  <div className="wizard-step__honesty-note">
                    <Icon name="info" size={16} />
                    <span>
                      No redesigned photo has been made for this design yet, or the last attempt failed. Use
                      "Create image" to make one; the floor plan above is the exact, always-available record of the layout.
                    </span>
                  </div>
                )}
              </div>
            </section>
          )}

          {activeTab === "feedback" && (
            <section id="panel-feedback" role="tabpanel" aria-labelledby="tab-feedback" className="design-detail-page__panel design-detail-page__no-print">
              <FeedbackBox
                sessionId={sessionId}
                onRefined={load}
                items={recommendation.items}
                currency={session.currency}
              />
            </section>
          )}
        </>
      )}
    </div>
  );
}
