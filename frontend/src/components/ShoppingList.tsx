import { useState } from "react";
import { api, ApiError } from "../api/client";
import type { BudgetVariant, Job, Recommendation } from "../api/types";
import { Icon } from "./Icon";
import { JobProgress } from "./JobProgress";
import { formatMoney } from "./roomTypes";

const ACTION_LABEL: Record<string, string> = { add: "New", keep: "Kept", replace: "Replacement", remove: "Remove" };

export function csvCell(value: string | number) {
  const s = String(value);
  return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
}

export function downloadCsv(rows: (string | number)[][], title: string) {
  const blob = new Blob([rows.map((r) => r.map(csvCell).join(",")).join("\n")], { type: "text/csv" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `${title.replace(/[^\w-]+/g, "-").toLowerCase()}-shopping-list.csv`;
  link.click();
  URL.revokeObjectURL(url);
}

/** Every recommended item with its real price and retailer link, the spend
 * against the budget, and a CSV/print export. Uses only stored data. */
export function ShoppingList({ recommendation, currency, title }: { recommendation: Recommendation; currency: string; title: string }) {
  const { items, total_cost: total, budget } = recommendation;
  const spentShare = budget > 0 ? Math.min(total / budget, 1) : 1;

  function exportCsv() {
    const rows = [
      ["Item", "Category", "Status", `Price (${currency})`, "Product link", "Price checked"],
      ...items.map((i) => [
        i.catalog_item.name, i.catalog_item.category, ACTION_LABEL[i.action] ?? i.action, i.catalog_item.price,
        i.catalog_item.product_url ?? "", i.catalog_item.price_verified_at ?? "",
      ]),
      ["Total", "", "", total, "", ""],
      ["Budget", "", "", budget, "", ""],
    ];
    downloadCsv(rows, title);
  }

  return (
    <div className="shopping-list">
      <div className="shopping-list__head">
        <div>
          <h3>Shopping list</h3>
          <p>
            <span className="num">{items.length}</span> items,{" "}
            <span className="num">{formatMoney(currency, total)}</span> of{" "}
            <span className="num">{formatMoney(currency, budget)}</span>
          </p>
        </div>
        <div className="shopping-list__actions design-detail-page__no-print">
          <button type="button" className="button-secondary" onClick={exportCsv}>
            <Icon name="download" size={16} />
            CSV
          </button>
          <button type="button" className="button-secondary" onClick={() => window.print()}>
            <Icon name="printer" size={16} />
            Print
          </button>
        </div>
      </div>

      <div
        className={`budget-meter${recommendation.within_budget ? "" : " budget-meter--over"}`}
        role="meter"
        aria-label="Spend against budget"
        aria-valuemin={0}
        aria-valuemax={budget}
        aria-valuenow={total}
      >
        <div className="budget-meter__fill" style={{ width: `${spentShare * 100}%` }} />
      </div>
      <p className={`budget-meter__note ${recommendation.within_budget ? "within-budget" : "over-budget"}`}>
        {recommendation.within_budget
          ? `${formatMoney(currency, budget - total)} left in your budget`
          : `${formatMoney(currency, total - budget)} over your budget`}
      </p>

      <div className="table-scroll">
        <table className="shopping-table">
          <thead>
            <tr>
              <th scope="col">Item</th>
              <th scope="col" className="num-col">Price</th>
              <th scope="col" className="design-detail-page__no-print">Buy</th>
            </tr>
          </thead>
          <tbody>
            {items.map((i) => (
              <tr key={i.id}>
                <td>
                  <span className="shopping-table__name">{i.catalog_item.name}</span>
                  <span className="shopping-table__cat">
                    {i.catalog_item.category} · {ACTION_LABEL[i.action] ?? i.action}
                  </span>
                </td>
                <td className="num-col num">{formatMoney(currency, i.catalog_item.price)}</td>
                <td className="design-detail-page__no-print">
                  {i.catalog_item.product_url ? (
                    <a href={i.catalog_item.product_url} target="_blank" rel="noopener noreferrer">
                      Retailer
                      <Icon name="external" size={14} />
                      <span className="visually-hidden">(opens in a new tab)</span>
                    </a>
                  ) : (
                    "No link"
                  )}
                </td>
              </tr>
            ))}
          </tbody>
          <tfoot>
            <tr>
              <th scope="row">Total</th>
              <td className="num-col num">{formatMoney(currency, total)}</td>
              <td className="design-detail-page__no-print" />
            </tr>
          </tfoot>
        </table>
      </div>
      <p className="shopping-list__fine">
        Prices are the retailer's listed price on the date each was checked (shown on each recommendation), not live prices.
      </p>
    </div>
  );
}

const VARIANT_LABEL: Record<BudgetVariant["name"], string> = { saver: "Saver", current: "Your budget", premium: "Premium" };

/** What the recommender picks at 0.6x, 1x and 1.5x the budget. Read-only
 * until "Use this budget", which is a normal budget change + regenerate. */
export function BudgetVariants({ sessionId, currency, onApplied }: { sessionId: number; currency: string; onApplied: () => void }) {
  const [variants, setVariants] = useState<BudgetVariant[] | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [jobId, setJobId] = useState<number | null>(null);

  async function load() {
    setLoading(true);
    setError(null);
    try {
      setVariants((await api.get<{ variants: BudgetVariant[] }>(`/api/sessions/${sessionId}/budget-variants`)).variants);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not compare budgets.");
    } finally {
      setLoading(false);
    }
  }

  async function apply(variant: BudgetVariant) {
    setError(null);
    setLoading(true); // disables "Use this budget" until the job starts: no double regenerate
    try {
      await api.patch(`/api/sessions/${sessionId}`, { budget: variant.budget });
      setJobId((await api.post<{ job_id: number }>(`/api/sessions/${sessionId}/generate`)).job_id);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not apply that budget.");
    } finally {
      setLoading(false);
    }
  }

  const current = variants?.find((v) => v.name === "current");
  const currentIds = new Set(current?.items.map((i) => i.catalog_item_id));
  const sameAsCurrent = (v: BudgetVariant) =>
    v.items.length === currentIds.size && v.items.every((i) => currentIds.has(i.catalog_item_id));

  return (
    <section className="budget-variants design-detail-page__no-print" aria-labelledby="budget-variants-title">
      <div className="shopping-list__head">
        <div>
          <h3 id="budget-variants-title">Compare budgets</h3>
          <p>What the recommender would pick at 60%, 100% and 150% of your budget. Nothing changes until you choose one.</p>
        </div>
        {!variants && (
          <button type="button" className="button-secondary" onClick={load} disabled={loading}>
            <Icon name="compare" size={16} />
            {loading ? "Comparing…" : "Compare budgets"}
          </button>
        )}
      </div>
      {error && (
        <div className="auth-form__error" role="alert">
          <Icon name="alert" size={16} />
          {error}
        </div>
      )}
      {jobId !== null && (
        <div className="surface" style={{ padding: 20 }}>
          <p>Regenerating your design at the new budget…</p>
          <JobProgress
            jobId={jobId}
            onDone={(_job: Job) => {
              setJobId(null);
              setVariants(null);
              onApplied();
            }}
            onError={(job: Job) => {
              setJobId(null);
              setError(job.error_message ?? "Regeneration failed.");
            }}
          />
        </div>
      )}
      {variants && jobId === null && (
        <div className="budget-variants__grid">
          {variants.map((v) => (
            <article key={v.name} className={`budget-variant${v.name === "current" ? " budget-variant--current" : ""}`}>
              <header>
                <h4>{VARIANT_LABEL[v.name]}</h4>
                <span className="num">{formatMoney(currency, v.budget)}</span>
              </header>
              <p className={`budget-variant__total ${v.within_budget ? "within-budget" : "over-budget"}`}>
                <span className="num">{formatMoney(currency, v.total_cost)}</span>{" "}
                {v.within_budget ? "spent" : "spent, over this budget"}
              </p>
              <ul>
                {v.items.map((i) => (
                  <li key={i.catalog_item_id} className={v.name !== "current" && !currentIds.has(i.catalog_item_id) ? "budget-variant__diff" : ""}>
                    <span>{i.name}</span>
                    <span className="num">{formatMoney(currency, i.price)}</span>
                  </li>
                ))}
              </ul>
              {v.name !== "current" && sameAsCurrent(v) && (
                <p className="budget-variant__same">Same picks as your budget: the catalogue has few options in these categories.</p>
              )}
              {v.name !== "current" && (
                <button type="button" className="button-secondary" onClick={() => apply(v)} disabled={loading}>
                  Use this budget
                </button>
              )}
            </article>
          ))}
        </div>
      )}
    </section>
  );
}
