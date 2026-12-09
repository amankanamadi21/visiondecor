import { useEffect, useRef, useState, type FormEvent } from "react";
import { api, ApiError } from "../api/client";
import { JobProgress } from "./JobProgress";
import { Icon } from "./Icon";
import { formatMoney } from "./roomTypes";

import type { FeedbackEntry, Job, RecommendationItem, StructuredDeltas } from "../api/types";

const SUGGESTIONS = [
  "Add a TV opposite the sofa",
  "Remove the lamp",
  "Make it cheaper",
  "Paint the walls sage green",
];

interface FeedbackBoxProps {
  sessionId: number;
  onRefined: () => void;
  items: RecommendationItem[];
  currency: string;
}

/** Turns the raw structured_deltas the feedback parser produced (D024) into
 * a sentence a user can actually read — catalog_item ids and field names
 * like `crowding_shift` mean nothing to them. Found missing during a real
 * browser walkthrough (2026-09-08): the box was showing raw JSON. */
function describeDeltas(deltas: StructuredDeltas, items: RecommendationItem[], currency: string): string {
  const nameById = new Map(items.map((item) => [item.catalog_item.id, item.catalog_item.name]));
  const parts: string[] = [];

  if (deltas.budget_delta) {
    const verb = deltas.budget_delta < 0 ? "Reducing" : "Increasing";
    parts.push(`${verb} budget by ${formatMoney(currency, Math.abs(deltas.budget_delta))}`);
  }
  if (deltas.style_shift) {
    parts.push(`Shifting style toward ${deltas.style_shift}`);
  }
  if (deltas.crowding_shift === "less") {
    parts.push("Making the room feel less crowded");
  } else if (deltas.crowding_shift === "more") {
    parts.push("Adding an extra piece of furniture beyond the usual set for this room");
  }
  if (deltas.wall_color) {
    parts.push(`Painting the walls ${deltas.wall_color}`);
  }
  if (deltas.requested_categories?.length) {
    parts.push(`Adding: ${deltas.requested_categories.join(", ")}`);
  }
  if (deltas.keep_item_ids?.length) {
    const names = deltas.keep_item_ids.map((id) => nameById.get(id) ?? `item #${id}`);
    parts.push(`Keeping: ${names.join(", ")}`);
  }
  if (deltas.remove_item_ids?.length) {
    const names = deltas.remove_item_ids.map((id) => nameById.get(id) ?? `item #${id}`);
    parts.push(`Removing: ${names.join(", ")}`);
  }
  if (deltas.notes) {
    parts.push(deltas.notes);
  }

  return parts.length > 0
    ? parts.join(". ") + "."
    : "No specific change was detected.";
}

interface ChatMessage {
  role: "user" | "assistant";
  text: string;
}

const GREETING: ChatMessage = { role: "assistant", text: "What would you like to change about this design?" };

/**
 * FR-7 feedback loop as a chat (2026-12-02). Each message changes only what
 * it asks for (backend refine job); the reply says exactly what changed.
 * A message that asks for no change is answered right away, with no job.
 */
export function FeedbackBox({ sessionId, onRefined, items, currency }: FeedbackBoxProps) {
  const [messages, setMessages] = useState<ChatMessage[]>([GREETING]);
  const [text, setText] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [jobId, setJobId] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const threadRef = useRef<HTMLDivElement>(null);
  // Keep the newest message in view as the conversation grows.
  useEffect(() => {
    const el = threadRef.current;
    if (el) el.scrollTo({ top: el.scrollHeight, behavior: "smooth" });
  }, [messages, jobId, submitting]);

  const replyText = (f: FeedbackEntry) => f.reply || `Understood: ${describeDeltas(f.structured_deltas, items, currency)}`;

  async function loadHistory(isStale = () => false) {
    const res = await api.get<{ feedback: FeedbackEntry[] }>(`/api/sessions/${sessionId}/feedback`);
    if (isStale()) return;
    setMessages([
      GREETING,
      // Oldest first by id: created_at can tie within a second.
      ...[...res.feedback].sort((a, b) => a.id - b.id).flatMap((f): ChatMessage[] => [
        { role: "user", text: f.raw_text },
        { role: "assistant", text: replyText(f) },
      ]),
    ]);
  }

  useEffect(() => {
    let stale = false;
    loadHistory(() => stale).catch(() => {});
    return () => { stale = true; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sessionId]);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    const message = text.trim();
    // Enter calls requestSubmit(), which ignores the disabled Send button.
    if (!message || submitting || jobId !== null) return;
    setError(null);
    setSubmitting(true);
    const mine: ChatMessage = { role: "user", text: message };
    setMessages((prev) => [...prev, mine]);
    setText("");
    try {
      const res = await api.post<{ feedback: FeedbackEntry; job_id: number | null }>(
        `/api/sessions/${sessionId}/feedback`,
        { raw_text: message }
      );
      if (res.job_id === null) {
        setMessages((prev) => [...prev, { role: "assistant", text: replyText(res.feedback) }]);
      } else {
        setJobId(res.job_id);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not submit feedback.");
      // Not sent: take the bubble back out and give the text back to edit.
      setMessages((prev) => prev.filter((m) => m !== mine));
      setText(message);
    } finally {
      setSubmitting(false);
    }
  }

  function handleJobError(job: Job) {
    setJobId(null);
    setError(job.error_message ?? "That change could not be applied. Please try again.");
  }

  async function handleDone() {
    setJobId(null);
    await loadHistory().catch(() => {}); // the job wrote the reply
    onRefined();
  }

  return (
    <div className="feedback-box feedback-box--chat">
      <h3><Icon name="chat" size={18} />Refine this design</h3>
      <p className="wizard-step__hint">Only what you ask for changes; everything else stays as it is.</p>
      {error && (
        <div className="auth-form__error" role="alert">
          <Icon name="alert" size={16} />
          {error}
        </div>
      )}
      <div className="feedback-chat__thread" aria-live="polite" ref={threadRef}>
        {messages.map((m, i) => (
          <div key={i} className={`feedback-chat__row feedback-chat__row--${m.role}`}>
            {m.role === "assistant" && <span className="feedback-chat__avatar" aria-hidden="true"><Icon name="sparkle" size={14} /></span>}
            <div className={`feedback-chat__bubble feedback-chat__bubble--${m.role}`}>{m.text}</div>
          </div>
        ))}
        {(submitting || jobId !== null) && (
          <div className="feedback-chat__row feedback-chat__row--assistant">
            <span className="feedback-chat__avatar" aria-hidden="true"><Icon name="sparkle" size={14} /></span>
            <div className="feedback-chat__bubble feedback-chat__bubble--assistant feedback-chat__bubble--pending">
              <span className="loader-dots feedback-chat__typing" aria-hidden="true"><i /><i /><i /></span>
              {jobId !== null ? <JobProgress jobId={jobId} onDone={handleDone} onError={handleJobError} /> : <span className="visually-hidden">Reading your message…</span>}
            </div>
          </div>
        )}
      </div>
      <div className="feedback-chat__suggestions" aria-label="Example requests">
        {SUGGESTIONS.map((suggestion) => (
          <button key={suggestion} type="button" onClick={() => setText(suggestion)} disabled={jobId !== null}>
            {suggestion}
          </button>
        ))}
      </div>
      <form onSubmit={handleSubmit} className="feedback-chat__composer">
        <label htmlFor="feedback-text" className="visually-hidden">Your feedback</label>
        <textarea
          id="feedback-text"
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault();
              e.currentTarget.form?.requestSubmit();
            }
          }}
          placeholder="What would you change? Enter to send, Shift+Enter for a new line."
          rows={2}
          disabled={jobId !== null}
        />
        <button type="submit" disabled={!text.trim() || submitting || jobId !== null}>
          {submitting ? "Sending…" : "Send"}
          {!submitting && <Icon name="arrow-right" size={16} />}
        </button>
      </form>
    </div>
  );
}
