import { useState, type FormEvent } from "react";
import type { Home, Style } from "../api/types";

const STYLES: Style[] = ["Modern", "Minimalist", "Contemporary", "Traditional", "Industrial", "Scandinavian"];

export interface HomeFields {
  name: string;
  budget: number | null;
  preferred_style: Style | null;
  preferred_colors: string[] | null;
}

/** Create or edit a home: name, total budget, optional shared style/colours. */
export function HomeForm({
  initial, submitLabel, onSubmit, onCancel,
}: { initial?: Home; submitLabel: string; onSubmit: (fields: HomeFields) => Promise<void>; onCancel: () => void }) {
  const [name, setName] = useState(initial?.name ?? "");
  const [budget, setBudget] = useState(initial?.budget != null ? String(initial.budget) : "");
  const [style, setStyle] = useState<Style | "">(initial?.preferred_style ?? "");
  const [colors, setColors] = useState(initial?.preferred_colors?.join(", ") ?? "");
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      const list = colors.split(",").map((c) => c.trim()).filter(Boolean);
      await onSubmit({
        name: name.trim(),
        budget: budget ? Number(budget) : null,
        preferred_style: style || null,
        preferred_colors: list.length ? list : null,
      });
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="home-form" onSubmit={submit}>
      <div className="home-form__grid">
        <label>
          Home name
          <input type="text" value={name} onChange={(e) => setName(e.target.value)} required maxLength={200} placeholder="e.g. Koramangala flat" />
        </label>
        <label>
          Total budget for every room
          <span className="input-prefix">
            <span aria-hidden="true">₹</span>
            <input type="number" min={0} inputMode="numeric" value={budget} onChange={(e) => setBudget(e.target.value)} placeholder="300000" />
          </span>
        </label>
        <label>
          Shared style (optional)
          <select value={style} onChange={(e) => setStyle(e.target.value as Style | "")}>
            <option value="">No shared style</option>
            {STYLES.map((s) => (
              <option key={s} value={s}>{s}</option>
            ))}
          </select>
        </label>
        <label>
          Shared colours (optional)
          <input type="text" value={colors} onChange={(e) => setColors(e.target.value)} placeholder="e.g. white, natural wood" />
        </label>
      </div>
      <div className="wizard-step__actions">
        <button type="button" className="button-secondary" onClick={onCancel}>Cancel</button>
        <button type="submit" disabled={busy || !name.trim()}>{busy ? "Saving…" : submitLabel}</button>
      </div>
    </form>
  );
}
