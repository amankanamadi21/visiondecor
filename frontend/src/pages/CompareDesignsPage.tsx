import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, API_BASE } from "../api/client";
import { CompareSlider } from "../components/CompareSlider";
import { CountUp } from "../motion/motion";
import { FloorPlanView } from "../components/FloorPlanView";
import { Skeleton } from "../components/Skeleton";
import { Icon } from "../components/Icon";
import { formatMoney, roomLabel } from "../components/roomTypes";
import type { DesignSession, IterationSummary, Layout, Recommendation } from "../api/types";

interface Side {
  iteration: number | null;
  recommendation: Recommendation | null;
  layout: Layout | null;
  failed?: boolean;
}

const EMPTY_SIDE: Side = { iteration: null, recommendation: null, layout: null };

/**
 * FR-9 (design comparison, brief PART 2/PART 36): each feedback-driven
 * refinement (FeedbackBox -> a new generate run) already creates a new
 * Recommendation/Layout row under an incrementing `iteration` — this page
 * doesn't add any new generation logic, it just lets the user pick two
 * existing iterations and see them side by side.
 */
export function CompareDesignsPage() {
  const { id } = useParams();
  const sessionId = Number(id);

  const [session, setSession] = useState<DesignSession | null>(null);
  const [iterations, setIterations] = useState<IterationSummary[] | null>(null);
  const [left, setLeft] = useState<Side>(EMPTY_SIDE);
  const [right, setRight] = useState<Side>(EMPTY_SIDE);
  const [notFound, setNotFound] = useState(false);

  // The iteration last asked for, per side: a slower, older response for
  // the same side is dropped instead of overwriting the newer pick.
  const wanted = useRef(new Map<(s: Side) => void, number>());
  const loadSide = useCallback(
    async (iteration: number, setSide: (s: Side) => void) => {
      wanted.current.set(setSide, iteration);
      let next: Side;
      try {
        const [recRes, layoutRes] = await Promise.all([
          api.get<{ recommendation: Recommendation }>(
            `/api/sessions/${sessionId}/recommendation?iteration=${iteration}`
          ),
          api.get<{ layout: Layout }>(`/api/sessions/${sessionId}/layout?iteration=${iteration}`),
        ]);
        next = { iteration, recommendation: recRes.recommendation, layout: layoutRes.layout };
      } catch {
        next = { iteration, recommendation: null, layout: null, failed: true };
      }
      if (wanted.current.get(setSide) === iteration) setSide(next);
    },
    [sessionId]
  );

  useEffect(() => {
    async function init() {
      try {
        const sessionRes = await api.get<{ session: DesignSession }>(`/api/sessions/${sessionId}`);
        setSession(sessionRes.session);

        const iterRes = await api.get<{ iterations: IterationSummary[] }>(
          `/api/sessions/${sessionId}/iterations`
        );
        setIterations(iterRes.iterations);

        if (iterRes.iterations.length >= 1) {
          const last = iterRes.iterations[iterRes.iterations.length - 1];
          loadSide(last.iteration, setLeft);
        }
        if (iterRes.iterations.length >= 2) {
          const secondLast = iterRes.iterations[iterRes.iterations.length - 2];
          loadSide(secondLast.iteration, setRight);
        }
      } catch {
        setNotFound(true);
      }
    }
    init();
  }, [sessionId, loadSide]);

  if (notFound) {
    return (
      <div className="design-detail-page">
        <div className="empty-state">
          <div className="empty-state__icon"><Icon name="alert" size={26} /></div>
          <h2>This design could not be found</h2>
          <Link to="/dashboard" className="button-primary">Back to your designs</Link>
        </div>
      </div>
    );
  }

  if (!session || iterations === null) {
    return (
      <div className="design-detail-page" aria-busy="true">
        <Skeleton className="skeleton--title" />
        <Skeleton className="skeleton--block" />
      </div>
    );
  }

  const title = session.title ?? `${roomLabel(session.room_type)} design`;

  if (iterations.length < 2) {
    return (
      <div className="design-detail-page">
        <Link to={`/designs/${sessionId}`} className="link-back"><Icon name="arrow-left" size={16} />Back to design</Link>
        <div className="empty-state" style={{ marginTop: 16 }}>
          <div className="empty-state__icon"><Icon name="compare" size={26} /></div>
          <h2>Nothing to compare yet</h2>
          <p>
            This design has {iterations.length} iteration{iterations.length === 1 ? "" : "s"}. Send feedback on it to
            create a refined second one, then come back here.
          </p>
        </div>
      </div>
    );
  }

  const leftIds = new Set(left.recommendation?.items.map((i) => i.catalog_item.id) ?? []);
  const rightIds = new Set(right.recommendation?.items.map((i) => i.catalog_item.id) ?? []);

  return (
    <div className="design-detail-page compare-designs-page">
      <Link to={`/designs/${sessionId}`} className="link-back"><Icon name="arrow-left" size={16} />Back to design</Link>
      <div className="page-head" style={{ marginTop: 8 }}>
        <div>
          <span className="eyebrow eyebrow--accent">Compare iterations</span>
          <h1>{title}</h1>
          <p className="page-head__sub">What changed between two iterations. Items that appear in only one design are marked.</p>
        </div>
      </div>

      {left.recommendation && right.recommendation && (
        <DiffStrip newer={left} older={right} currency={session.currency} />
      )}

      {left.layout?.visualization && right.layout?.visualization && (
        <div className="compare-hero" data-reveal>
          <CompareSlider
            key={`${left.iteration}-${right.iteration}`}
            before={`${API_BASE}${right.layout.visualization.image_url}`}
            after={`${API_BASE}${left.layout.visualization.image_url}`}
            beforeAlt={`Design B, iteration ${right.iteration}`}
            afterAlt={`Design A, iteration ${left.iteration}`}
            beforeLabel={`B · Iteration ${right.iteration}`}
            afterLabel={`A · Iteration ${left.iteration}`}
          />
        </div>
      )}

      <div className="compare-columns">
        <CompareColumn label="A" side={left} otherIds={rightIds} otherLabel="B" iterations={iterations} currency={session.currency} onSelect={(iter) => loadSide(iter, setLeft)} />
        <CompareColumn label="B" side={right} otherIds={leftIds} otherLabel="A" iterations={iterations} currency={session.currency} onSelect={(iter) => loadSide(iter, setRight)} />
      </div>
    </div>
  );
}

function CompareColumn({
  label,
  side,
  otherIds,
  otherLabel,
  iterations,
  currency,
  onSelect,
}: {
  label: string;
  side: Side;
  otherIds: Set<number>;
  otherLabel: string;
  iterations: IterationSummary[];
  currency: string;
  onSelect: (iteration: number) => void;
}) {
  return (
    <section className="compare-column" aria-label={`Design ${label}`} data-reveal style={{ ["--i" as string]: label === "A" ? 0 : 1 }}>
      <div className="compare-column__header">
        <h2 style={{ fontSize: 20 }}>Design {label}</h2>
        <select value={side.iteration ?? ""} onChange={(e) => onSelect(Number(e.target.value))} aria-label={`Iteration shown as design ${label}`}>
          {iterations.map((it) => (
            <option key={it.iteration} value={it.iteration}>
              Iteration {it.iteration} · {formatMoney(currency, it.total_cost)}
              {it.layout_score != null ? ` · score ${it.layout_score.toFixed(2)}` : ""}
            </option>
          ))}
        </select>
      </div>

      {side.recommendation && side.layout ? (
        <>
          <div className="compare-column__stats">
            <div className="stat">
              <div className="stat__label">Total cost</div>
              <CountUp className="stat__value num" value={side.recommendation.total_cost} format={(n) => formatMoney(currency, Math.round(n))} />
              <div className={`stat__sub ${side.recommendation.within_budget ? "within-budget" : "over-budget"}`}>
                {side.recommendation.within_budget ? "Within budget" : "Over budget"}
              </div>
            </div>
            <div className="stat">
              <div className="stat__label">Layout score</div>
              <CountUp className="stat__value num" value={side.layout.layout_score} format={(n) => n.toFixed(3)} />
              <div className="stat__sub">of 1.000</div>
            </div>
          </div>

          <ul className="compare-item-list">
            {side.recommendation.items.map((item) => {
              const unique = !otherIds.has(item.catalog_item.id);
              return (
                <li key={item.id} className={unique ? "compare-item--diff" : undefined}>
                  <span>
                    {item.catalog_item.name}
                    {unique && <span className="badge badge--accent">Not in {otherLabel}</span>}
                  </span>
                  <span className="num">{formatMoney(item.catalog_item.currency, item.catalog_item.price)}</span>
                </li>
              );
            })}
          </ul>

          {side.layout.floorplan_svg && <FloorPlanView key={side.iteration} svg={side.layout.floorplan_svg} animate />}
        </>
      ) : side.failed ? (
        <p className="auth-form__error" role="alert">
          <Icon name="alert" size={16} />
          Couldn't load iteration {side.iteration}. Pick another iteration, or refresh to retry.
        </p>
      ) : (
        <Skeleton className="skeleton--block" />
      )}
    </section>
  );
}

/** The headline difference between the two chosen iterations, read from
 * their real recommendations: cost change and items added or removed. */
function DiffStrip({ newer, older, currency }: { newer: Side; older: Side; currency: string }) {
  const a = newer.recommendation!, b = older.recommendation!;
  const delta = a.total_cost - b.total_cost;
  const bIds = new Set(b.items.map((i) => i.catalog_item.id));
  const aIds = new Set(a.items.map((i) => i.catalog_item.id));
  const added = a.items.filter((i) => !bIds.has(i.catalog_item.id));
  const removed = b.items.filter((i) => !aIds.has(i.catalog_item.id));
  const scoreDelta = newer.layout && older.layout ? newer.layout.layout_score - older.layout.layout_score : null;
  return (
    <section className="diff-strip" aria-label="Differences from B to A" data-reveal>
      <div className="diff-strip__stat">
        <span className="stat__label">Cost change, B → A</span>
        <CountUp
          className={`diff-strip__value display-num ${delta > 0 ? "diff--up" : delta < 0 ? "diff--down" : ""}`}
          value={delta}
          format={(n) => `${n > 0 ? "+" : n < 0 ? "−" : ""}${formatMoney(currency, Math.abs(Math.round(n)))}`}
        />
      </div>
      {scoreDelta !== null && (
        <div className="diff-strip__stat">
          <span className="stat__label">Layout score change</span>
          <CountUp className="diff-strip__value display-num" value={scoreDelta} format={(n) => `${n >= 0 ? "+" : "−"}${Math.abs(n).toFixed(3)}`} />
        </div>
      )}
      <div className="diff-strip__items">
        {added.length === 0 && removed.length === 0 && <span className="muted">Same pieces in both.</span>}
        {added.map((i) => <span key={`a${i.id}`} className="diff-chip diff-chip--added">+ {i.catalog_item.name}</span>)}
        {removed.map((i) => <span key={`r${i.id}`} className="diff-chip diff-chip--removed">− {i.catalog_item.name}</span>)}
      </div>
    </section>
  );
}
