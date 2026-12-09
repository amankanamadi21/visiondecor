import { useState } from "react";
import type { Style } from "../api/types";

// Each sample photo's style probabilities, produced by this app's own style
// classifier (ai/style_recognition, CLIP RN50-quickgelu zero-shot) run once
// on /public/samples on 2026-11-11 — not hand-assigned labels. Regenerate if
// the photos or the model change.
const PHOTOS: { file: string; alt: string; probs: Record<Style, number> }[] = [
  { file: "bedroom_modern_spacious", alt: "A spacious, pared-back bedroom", probs: { Contemporary: 0.131, Industrial: 0.01, Minimalist: 0.579, Modern: 0.2, Scandinavian: 0.074, Traditional: 0.006 } },
  { file: "bedroom_small_scandinavian", alt: "A small bedroom in pale wood and white", probs: { Contemporary: 0.041, Industrial: 0.03, Minimalist: 0.171, Modern: 0.075, Scandinavian: 0.669, Traditional: 0.014 } },
  { file: "living_room_minimalist_sparse", alt: "A sparse, bright living room", probs: { Contemporary: 0.284, Industrial: 0.01, Minimalist: 0.297, Modern: 0.361, Scandinavian: 0.039, Traditional: 0.009 } },
  { file: "living_room_modern_cluttered", alt: "A furnished living room with patterned pieces", probs: { Contemporary: 0.108, Industrial: 0.049, Minimalist: 0.014, Modern: 0.123, Scandinavian: 0.066, Traditional: 0.64 } },
  { file: "office_contemporary_empty", alt: "An empty, light office", probs: { Contemporary: 0.19, Industrial: 0.092, Minimalist: 0.346, Modern: 0.259, Scandinavian: 0.033, Traditional: 0.081 } },
  { file: "office_traditional_cluttered", alt: "A busy home office with wood and metal", probs: { Contemporary: 0.058, Industrial: 0.332, Minimalist: 0.026, Modern: 0.066, Scandinavian: 0.304, Traditional: 0.213 } },
  { file: "other_room_flexible_empty", alt: "An empty room with period details", probs: { Contemporary: 0.187, Industrial: 0.038, Minimalist: 0.156, Modern: 0.285, Scandinavian: 0.022, Traditional: 0.312 } },
  { file: "study_room_industrial", alt: "A study with dark metal and concrete tones", probs: { Contemporary: 0.026, Industrial: 0.28, Minimalist: 0.557, Modern: 0.119, Scandinavian: 0.002, Traditional: 0.015 } },
  { file: "study_room_scandinavian_cozy", alt: "A cosy study with soft textiles and wood", probs: { Contemporary: 0.053, Industrial: 0.109, Minimalist: 0.048, Modern: 0.126, Scandinavian: 0.558, Traditional: 0.106 } },
];

/** Your taste = the average of the style probabilities of the rooms you
 * picked; the top style is suggested, never forced. */
export function tasteProfile(picked: string[]): [Style, number][] {
  const chosen = PHOTOS.filter((p) => picked.includes(p.file));
  if (!chosen.length) return [];
  const styles = Object.keys(chosen[0].probs) as Style[];
  return styles
    .map((s): [Style, number] => [s, chosen.reduce((sum, p) => sum + p.probs[s], 0) / chosen.length])
    .sort((a, b) => b[1] - a[1]);
}

export function StyleQuiz({ onSuggest }: { onSuggest: (style: Style) => void }) {
  const [picked, setPicked] = useState<string[]>([]);
  const profile = tasteProfile(picked);

  function toggle(file: string) {
    const next = picked.includes(file) ? picked.filter((f) => f !== file) : [...picked, file];
    setPicked(next);
    const top = tasteProfile(next)[0];
    if (top) onSuggest(top[0]);
  }

  return (
    <details className="style-quiz">
      <summary>Not sure? Pick the rooms you like</summary>
      <p className="wizard-step__hint">
        Tap any rooms whose look you like. Each photo's style mix comes from our style model, and the style your picks
        share most is selected below. You can still change it.
      </p>
      <div className="style-quiz__grid">
        {PHOTOS.map((p) => (
          <button
            key={p.file}
            type="button"
            className={`style-quiz__photo${picked.includes(p.file) ? " selected" : ""}`}
            aria-pressed={picked.includes(p.file)}
            onClick={() => toggle(p.file)}
          >
            <img src={`/samples/${p.file}.jpg`} alt={p.alt} loading="lazy" />
          </button>
        ))}
      </div>
      {profile.length > 0 && (
        // data-reveal: a .score-bar__fill stays at scaleX(0) until an ancestor is [data-shown].
        <div className="style-quiz__profile" aria-live="polite" data-reveal>
          <p>
            Your mix from <span className="num">{picked.length}</span> {picked.length === 1 ? "room" : "rooms"}:
          </p>
          {profile.slice(0, 3).map(([style, share]) => (
            <div key={style} className="score-bar">
              <span>{style}</span>
              <div className="score-bar__track" role="meter" aria-label={style} aria-valuemin={0} aria-valuemax={1} aria-valuenow={share}>
                <div className="score-bar__fill" style={{ width: `${share * 100}%` }} />
              </div>
              <span className="score-bar__value">{Math.round(share * 100)}%</span>
            </div>
          ))}
        </div>
      )}
    </details>
  );
}
