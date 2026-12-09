import { CountUp } from "../motion/motion";
import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { BudgetSuggestions, Home } from "../api/types";
import { formatMoney } from "./roomTypes";

type Choice = "saver" | "recommended" | "premium" | "home" | "custom";
const TIER_LABEL: Record<string, { label: string; hint: string }> = {
  saver: { label: "Saver", hint: "Cheapest option in each category" },
  recommended: { label: "Recommended", hint: "Mid-priced option in each category" },
  premium: { label: "Premium", hint: "Top-priced option in each category" },
};

/** The wizard's budget step (2026-11-12): suggested totals priced from real
 * catalog items for the categories this room will get, a home's floor-area
 * share when the room belongs to a home, or a custom amount. Falls back to
 * the plain input when suggestions can't be computed (no dimensions). */
export function BudgetPicker({
  sessionId, style, currency, homeId, value, onChange,
}: { sessionId: number; style: string; currency: string; homeId: number | null; value: string; onChange: (v: string) => void }) {
  const [suggestions, setSuggestions] = useState<BudgetSuggestions | null>(null);
  const [homeShare, setHomeShare] = useState<number | null>(null);
  const [choice, setChoice] = useState<Choice>("recommended");

  // `stale` drops a response that lands after a newer request (quick style
  // switches), so the cards always show the last style picked.
  useEffect(() => {
    let stale = false;
    const q = style ? `?style=${encodeURIComponent(style)}` : "";
    api.get<BudgetSuggestions>(`/api/sessions/${sessionId}/budget-suggestions${q}`)
      .then((s) => !stale && setSuggestions(s))
      .catch(() => !stale && setSuggestions(null));
    return () => { stale = true; };
  }, [sessionId, style]);

  useEffect(() => {
    if (!homeId) return;
    let stale = false;
    api.get<{ home: Home }>(`/api/homes/${homeId}`)
      .then(({ home }) => !stale && setHomeShare(home.rooms.find((r) => r.id === sessionId)?.suggested_budget ?? null))
      .catch(() => {});
    return () => { stale = true; };
  }, [homeId, sessionId]);

  // Keep the budget in step with the chosen card when its total changes
  // (a style change can add a replacement category).
  useEffect(() => {
    if (choice === "custom") return;
    const total = choice === "home" ? homeShare : suggestions?.tiers.find((t) => t.name === choice)?.total;
    if (total != null) onChange(String(Math.round(total)));
  }, [choice, suggestions, homeShare]); // eslint-disable-line react-hooks/exhaustive-deps

  const input = (
    <span className="input-prefix">
      <span aria-hidden="true">{currency === "INR" ? "₹" : currency}</span>
      <input
        type="number" inputMode="numeric" min={0} value={value} onChange={(e) => onChange(e.target.value)}
        placeholder="60000" required aria-label="Total budget" autoFocus={choice === "custom"}
      />
    </span>
  );

  if (!suggestions || suggestions.tiers.every((t) => t.items.length === 0)) {
    return (
      <div className="budget-picker">
        <p className="budget-picker__title">Total budget</p>
        {input}
        <p className="field__hint">In {currency === "INR" ? "rupees" : currency}. A category can go over its share when nothing cheaper fits; we'll show by how much.</p>
      </div>
    );
  }

  const categories = suggestions.tiers[0].items.map((i) => i.category);
  const cards: { key: Choice; label: string; hint: string; total: number | null }[] = [
    ...suggestions.tiers.map((t) => ({ key: t.name as Choice, ...TIER_LABEL[t.name], total: t.total })),
    ...(homeShare != null ? [{ key: "home" as Choice, label: "Home share", hint: "This room's floor-area share of your home budget", total: homeShare }] : []),
    { key: "custom", label: "Custom", hint: "Enter your own amount", total: null },
  ];

  return (
    <fieldset className="budget-picker">
      <legend className="budget-picker__title">Total budget</legend>
      <p className="field__hint">
        Priced from real catalog items for the {categories.length} {categories.length === 1 ? "piece" : "pieces"} this
        room will get ({categories.join(", ")}){suggestions.prices_checked && `, prices checked ${suggestions.prices_checked}`}.
      </p>
      <div className="budget-picker__grid">
        {cards.map((c) => (
          <label key={c.key} className={`budget-option${choice === c.key ? " selected" : ""}`} data-reveal style={{ ["--i" as string]: cards.indexOf(c) }}>
            <input type="radio" name="budget_choice" checked={choice === c.key} onChange={() => setChoice(c.key)} />
            <span className="budget-option__label">
              {c.label}
              {c.key === "recommended" && <span className="badge badge--accent">Suggested</span>}
            </span>
            {c.total != null ? (
              <CountUp className="budget-option__total display-num" value={c.total} format={(n) => formatMoney(currency, Math.round(n))} />
            ) : (
              <span className="budget-option__total budget-option__total--open">Your amount</span>
            )}
            <span className="budget-option__hint">{c.hint}</span>
          </label>
        ))}
      </div>
      {choice === "custom" && input}
      {suggestions.skipped.length > 0 && (
        <p className="field__hint">No catalog items yet for: {suggestions.skipped.join(", ")}, so they aren't priced.</p>
      )}
    </fieldset>
  );
}
