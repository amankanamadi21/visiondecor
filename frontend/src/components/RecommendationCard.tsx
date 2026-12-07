import { CountUp } from "../motion/motion";
import { useState } from "react";
import type { RecommendationItem, ScoreFactor } from "../api/types";
import { Icon } from "./Icon";
import { formatMoney } from "./roomTypes";

type ScoreKey = ScoreFactor;
const SCORE_ITEMS: { key: ScoreKey; label: string }[] = [
  { key: "style_match", label: "Style match" },
  { key: "color_match", label: "Colour match" },
  { key: "budget_fit", label: "Budget fit" },
  { key: "space_fit", label: "Space fit" },
  { key: "affinity", label: "Your past picks" },
];

const ACTION_LABEL: Record<RecommendationItem["action"], string> = {
  add: "New",
  keep: "Kept",
  replace: "Replacement",
  remove: "Remove",
};

/** What this item beat, straight from the stored scores. Designs generated
 * before runner-ups were recorded have no data, so nothing is shown. */
function WhyThis({ item }: { item: RecommendationItem }) {
  const { runner_up: runner, candidates_considered: considered } = item.score_breakdown;
  if (runner === undefined || considered === undefined) return null;
  const c = item.catalog_item;
  const label = (k: ScoreFactor) => SCORE_ITEMS.find((s) => s.key === k)!.label.toLowerCase();

  return (
    <details className="why-this">
      <summary>Why this one?</summary>
      {runner === null ? (
        <p>It was the only {c.category} in the catalogue that could be considered, so there was nothing to compare it with.</p>
      ) : (
        <>
          <p>
            Chosen from <span className="num">{considered}</span> {c.category} options in the catalogue. Runner-up:{" "}
            <strong>{runner.name}</strong> at <span className="num">{formatMoney(c.currency, runner.price)}</span>.
          </p>
          <dl className="why-this__facts">
            <div>
              <dt>Overall score</dt>
              <dd className="num">
                {runner.chosen_total_score.toFixed(2)} vs {runner.total_score.toFixed(2)}
              </dd>
            </div>
            <div>
              <dt>Biggest difference</dt>
              <dd>{runner.deciding_factor ? label(runner.deciding_factor) : "none, tied on every factor"}</dd>
            </div>
            <div>
              <dt>Price</dt>
              <dd className="num">
                {c.price === runner.price
                  ? "same price"
                  : `${formatMoney(c.currency, Math.abs(c.price - runner.price))} ${c.price < runner.price ? "cheaper" : "more expensive"}`}
              </dd>
            </div>
          </dl>
        </>
      )}
    </details>
  );
}

export function RecommendationCard({ item, index = 0 }: { item: RecommendationItem; index?: number }) {
  const c = item.catalog_item;
  const isMock = c.data_source === "MOCK";
  const [imageFailed, setImageFailed] = useState(false);
  const scores = SCORE_ITEMS.map(({ key, label }) => ({ key, label, value: item.score_breakdown[key] ?? 0 }));
  const top = Math.max(...scores.map((s) => s.value));
  const citations = item.score_breakdown.principle_citations ?? [];

  return (
    <article className="recommendation-card" data-reveal style={{ ["--i" as string]: Math.min(index, 3) }}>
      <div className="recommendation-card__media">
        {imageFailed || !c.image_url ? (
          // The retailer's own photo didn't load (some block hotlinking):
          // say so plainly rather than show a broken image or a stand-in.
          <div className="recommendation-card__noimg">
            <Icon name="image" size={28} />
            <span>Retailer photo unavailable</span>
          </div>
        ) : (
          <img src={c.image_url} alt={c.name} loading="lazy" onError={() => setImageFailed(true)} />
        )}
      </div>
      <div className="recommendation-card__body">
        <div className="recommendation-card__header">
          <div>
            <h3>{c.name}</h3>
            <p className="recommendation-card__cat">
              <span className="recommendation-card__catname">{c.category}</span> · <span className="num">{Math.round(c.width_cm)} × {Math.round(c.depth_cm)} cm</span>
            </p>
          </div>
          <span className={`badge recommendation-card__action${item.action === "add" ? " badge--accent" : ""}`}>
            {ACTION_LABEL[item.action]}
          </span>
        </div>

        <div className="recommendation-card__price">
          <CountUp className="num" value={c.price} format={(n) => formatMoney(c.currency, Math.round(n))} />
          {isMock ? (
            <span className="mock-badge" title="Placeholder demo data, not a real product or price.">
              Mock data
            </span>
          ) : (
            c.product_url && (
              <a className="recommendation-card__real-link" href={c.product_url} target="_blank" rel="noopener noreferrer">
                View product
                <Icon name="external" size={14} />
                <span className="visually-hidden">(opens the retailer's site in a new tab)</span>
              </a>
            )
          )}
        </div>
        {!isMock && c.price_verified_at && (
          <p className="recommendation-card__verified">
            Real product. Price and link checked {c.price_verified_at}; the photo is the retailer's own.
          </p>
        )}

        <div className="recommendation-card__scores" aria-label="Score breakdown">
          {scores.map(({ key, label, value }) => (
            <div key={key} className={`score-bar${value === top ? " score-bar--top" : ""}`}>
              <span>{label}</span>
              <div
                className="score-bar__track"
                role="meter"
                aria-label={label}
                aria-valuemin={0}
                aria-valuemax={1}
                aria-valuenow={value}
              >
                <div className="score-bar__fill" style={{ width: `${value * 100}%` }} />
              </div>
              <span className="score-bar__value">{value.toFixed(2)}</span>
            </div>
          ))}
        </div>

        <p className="recommendation-card__rationale">{item.rationale}</p>
        <WhyThis item={item} />
        {citations.length > 0 && (
          <div className="recommendation-card__cites">
            <span>Design rules cited</span>
            {citations.map((code) => (
              <span key={code} className="chip chip--code">
                {code}
              </span>
            ))}
          </div>
        )}
      </div>
    </article>
  );
}
