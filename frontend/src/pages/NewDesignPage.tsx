import { useEffect, useMemo, useState, type ChangeEvent, type FormEvent } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { api, ApiError } from "../api/client";
import { JobProgress } from "../components/JobProgress";
import { DetectedObjectsPanel } from "../components/DetectedObjectsPanel";
import { StyleQuiz } from "../components/StyleQuiz";
import { BudgetPicker } from "../components/BudgetPicker";
import { Icon } from "../components/Icon";
import { ROOM_TYPE_META } from "../components/roomTypes";
import type { DesignSession, Home, Job, RoomImage, RoomType, Style, StyleResult } from "../api/types";

type Step = "room_type" | "image_source" | "room_choices" | "preferences" | "processing" | "generating";

const CROWDED_FREE_SPACE_THRESHOLD = 0.25; // matches backend/api/design.py's _room_condition_summary

const ROOM_TYPES: { value: RoomType; label: string }[] = [
  { value: "living_room", label: "Living room" },
  { value: "bedroom", label: "Bedroom" },
  { value: "office", label: "Home office" },
  { value: "study_room", label: "Study room" },
  { value: "other", label: "Other" },
];

const STEP_LABELS = ["Room", "Photo", "Your furniture", "Preferences", "Generate"];
const MAX_EXTRA_PHOTOS = 2; // backend: ai/room_analysis/db_adapter.py MAX_EXTRA_VIEWS

const STYLES: Style[] = ["Modern", "Minimalist", "Contemporary", "Traditional", "Industrial", "Scandinavian"];

// D022 — sample rooms are recognized by the backend via content hash once
// "uploaded" through the normal endpoint; the mapping to a labeled fixture
// name is display-only here, matching ai/room_analysis/fixtures.py.
const SAMPLE_ROOMS: { file: string; label: string; description: string; matchesRoomType: RoomType }[] = [
  {
    file: "bedroom_small_scandinavian",
    label: "Small Scandinavian Bedroom",
    description: "A small, mostly empty bedroom with one old wardrobe.",
    matchesRoomType: "bedroom",
  },
  {
    file: "living_room_modern_cluttered",
    label: "Living Room With Dated Furniture",
    description: "An old sofa and a CRT-era TV stand, awkwardly placed.",
    matchesRoomType: "living_room",
  },
  {
    file: "study_room_industrial",
    label: "Industrial-Style Study",
    description: "A compact study with one existing desk.",
    matchesRoomType: "study_room",
  },
  {
    file: "office_contemporary_empty",
    label: "Empty Contemporary Office",
    description: "A nearly empty home office — needs almost everything.",
    matchesRoomType: "office",
  },
  {
    file: "bedroom_modern_spacious",
    label: "Spacious Modern Bedroom",
    description: "A spacious bedroom with an existing bed frame to style around.",
    matchesRoomType: "bedroom",
  },
  {
    file: "living_room_minimalist_sparse",
    label: "Sparse Minimalist Living Room",
    description: "A large, nearly bare living room with just a rug.",
    matchesRoomType: "living_room",
  },
  {
    file: "study_room_scandinavian_cozy",
    label: "Cozy Scandinavian Study",
    description: "A cozy study with a reading chair already in place.",
    matchesRoomType: "study_room",
  },
  {
    file: "office_traditional_cluttered",
    label: "Traditional Home Office",
    description: "An old oak desk and dark-wood bookshelf.",
    matchesRoomType: "office",
  },
  {
    file: "other_room_flexible_empty",
    label: "Flexible Empty Room",
    description: "A fully empty multipurpose room — the most open-ended case.",
    matchesRoomType: "other",
  },
];

/** FR-1/FR-2/FR-4 wizard: room type -> image (sample or real upload) ->
 * preferences -> generate. Sample rooms are a documented, disclosed stand-in
 * for real CV (decision D022) — never presented as if a real photo was
 * analyzed; the results page repeats this disclosure from the API's own
 * `is_sample_room` flag, not just here. */
export function NewDesignPage() {
  const navigate = useNavigate();
  // Whole-home planning (2026-11-11): /designs/new?home=<id> adds the new
  // room to that home and starts from the home's shared style and colours.
  const homeId = Number(useSearchParams()[0].get("home")) || null;
  const [home, setHome] = useState<Home | null>(null);
  const [step, setStep] = useState<Step>("room_type");
  const [roomType, setRoomType] = useState<RoomType | "">("");
  const [session, setSession] = useState<DesignSession | null>(null);
  const [isSampleRoom, setIsSampleRoom] = useState(false);
  const [hasKnownDimensions, setHasKnownDimensions] = useState(false);
  const [roomWidthCm, setRoomWidthCm] = useState("");
  const [roomLengthCm, setRoomLengthCm] = useState("");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  // Other angles of the same room (2026-11-11 multi-photo rooms) — sent
  // after the main photo as `extra_view` uploads; the backend allows two.
  const [extraFiles, setExtraFiles] = useState<File[]>([]);
  // Local previews only (object URLs of the user's own files): the chosen
  // photo in the drop zone, and the photo being analysed under the scan line.
  const [scanPhoto, setScanPhoto] = useState<string | null>(null);
  const [dragOver, setDragOver] = useState(false);
  const previewUrl = useMemo(() => (selectedFile ? URL.createObjectURL(selectedFile) : null), [selectedFile]);
  useEffect(() => () => { if (previewUrl) URL.revokeObjectURL(previewUrl); }, [previewUrl]);
  const [extraStyleJobIds, setExtraStyleJobIds] = useState<number[]>([]);
  const [extraUploadNote, setExtraUploadNote] = useState<string | null>(null);
  const [jobId, setJobId] = useState<number | null>(null);
  const [styleJobId, setStyleJobId] = useState<number | null>(null);
  const [styleResult, setStyleResult] = useState<StyleResult | null>(null);
  const [preferredStyle, setPreferredStyle] = useState<Style | "">("");
  const [colorsText, setColorsText] = useState("");
  const [budget, setBudget] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  // Upfront room-customization choices (2026-11-09) — one choice per
  // detected CATEGORY (not per physical item), since the recommendation
  // engine only ever decides keep-vs-replace at category granularity (see
  // ai/recommendation/scoring.py). A category not in this set defaults to
  // "keep" — matching what happens automatically when nothing overrides it.
  const [replaceCategories, setReplaceCategories] = useState<Set<string>>(new Set());
  const [reduceCrowding, setReduceCrowding] = useState(false);

  useEffect(() => {
    if (!homeId) return;
    api.get<{ home: Home }>(`/api/homes/${homeId}`).then(({ home }) => {
      setHome(home);
      if (home.preferred_style) setPreferredStyle(home.preferred_style);
      if (home.preferred_colors) setColorsText(home.preferred_colors.join(", "));
    }).catch(() => {});
  }, [homeId]);

  async function handleCreateSession(e: FormEvent) {
    e.preventDefault();
    if (!roomType) return;
    setError(null);
    setSubmitting(true);
    try {
      // Reuse a session created on an earlier try whose home attach failed,
      // instead of creating a second, orphaned one.
      const created = session ?? (await api.post<{ session: DesignSession }>("/api/sessions", { room_type: roomType })).session;
      setSession(created);
      if (home) await api.post(`/api/homes/${home.id}/rooms`, { session_id: created.id });
      setStep("image_source");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not create the design session.");
    } finally {
      setSubmitting(false);
    }
  }

  /** Each extra photo is uploaded on its own after the main one; one that
   * fails (unreadable file, say) is reported but doesn't stop the design. */
  async function uploadExtraViews(sessionId: number, files: File[]): Promise<number[]> {
    const jobIds: number[] = [];
    const failed: string[] = [];
    for (const file of files) {
      const formData = new FormData();
      formData.append("image", file);
      formData.append("extra_view", "true");
      try {
        const res = await api.postForm<{ style_job_id: number | null }>(`/api/sessions/${sessionId}/image`, formData);
        if (res.style_job_id !== null) jobIds.push(res.style_job_id);
      } catch (err) {
        failed.push(`${file.name}: ${err instanceof ApiError ? err.message : "could not be uploaded"}`);
      }
    }
    setExtraUploadNote(failed.length ? `Not added: ${failed.join("; ")}` : null);
    return jobIds;
  }

  async function uploadImage(fileToUpload: File, scanSrc: string | null, dimensions?: { width: string; length: string }, extras: File[] = []) {
    if (!session) return;
    setScanPhoto(scanSrc);
    setError(null);
    setSubmitting(true);
    try {
      const formData = new FormData();
      formData.append("image", fileToUpload);
      // D004 (locked 2026-09-08): both-or-neither — a single dimension can't
      // be used, and the backend rejects a lone one anyway.
      if (dimensions?.width && dimensions?.length) {
        formData.append("room_width_cm", dimensions.width);
        formData.append("room_length_cm", dimensions.length);
      }
      const res = await api.postForm<{
        room_image: RoomImage;
        is_sample_room: boolean;
        job_id: number;
        style_job_id: number | null;
      }>(`/api/sessions/${session.id}/image`, formData);
      setIsSampleRoom(res.is_sample_room);
      setHasKnownDimensions(res.is_sample_room || Boolean(dimensions?.width && dimensions?.length));
      setExtraStyleJobIds(!res.is_sample_room && extras.length ? await uploadExtraViews(session.id, extras) : []);
      setJobId(res.job_id);
      setStyleJobId(res.style_job_id);
      setStep("processing");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not upload the image.");
    } finally {
      setSubmitting(false);
    }
  }

  function handleFileChange(e: ChangeEvent<HTMLInputElement>) {
    setError(null);
    setSelectedFile(e.target.files?.[0] ?? null);
  }

  function handleExtraFilesChange(e: ChangeEvent<HTMLInputElement>) {
    setExtraFiles(Array.from(e.target.files ?? []).slice(0, MAX_EXTRA_PHOTOS));
  }

  function handleUploadClick() {
    if (!selectedFile) return;
    // Inputs aren't in a <form>, so min/max aren't enforced by the browser.
    const dims = [roomWidthCm, roomLengthCm].filter(Boolean).map(Number);
    if (dims.length === 1 || dims.some((d) => !(d >= 50 && d <= 3000))) {
      setError("Enter both room width and length, each between 50 and 3000 cm, or leave both empty.");
      return;
    }
    uploadImage(selectedFile, previewUrl, { width: roomWidthCm, length: roomLengthCm }, extraFiles);
  }

  async function handleUseSample(sampleFile: string) {
    const src = `/samples/${sampleFile}.jpg`;
    setError(null);
    setSubmitting(true); // disables every sample card during the fetch, not only the upload
    try {
      const res = await fetch(src);
      if (!res.ok) throw new Error(String(res.status));
      const sampleAsFile = new File([await res.blob()], `${sampleFile}.jpg`, { type: "image/jpeg" });
      await uploadImage(sampleAsFile, src); // dimensions never sent for samples — the fixture's own always win
    } catch {
      setError("Could not load that sample room. Please try again.");
      setSubmitting(false);
    }
  }

  /** The style/detection job (style_job_id) runs independently of the
   * preprocess job we're actually polling in the UI, and can still be in
   * progress when preprocess finishes — waiting for it here (not just
   * preprocess) is what makes fetching /style below reliable rather than
   * racing a 404. Found via a real browser walkthrough, not assumed. */
  async function waitForJobDone(id: number, timeoutMs = 30000): Promise<void> {
    const deadline = Date.now() + timeoutMs;
    while (Date.now() < deadline) {
      const res = await api.get<{ job: Job }>(`/api/jobs/${id}`);
      if (res.job.status === "done" || res.job.status === "failed") return;
      await new Promise((resolve) => setTimeout(resolve, 500));
    }
  }

  /** Groups eligible detected furniture (category != null) by category, so
   * the room-choices step asks one question per category (not per physical
   * item — the scoring engine only ever decides keep-vs-replace at category
   * granularity). */
  function eligibleCategories(result: StyleResult): Record<string, string[]> {
    const counts: Record<string, Record<string, number>> = {};
    for (const item of result.detected_objects.furniture) {
      if (item.category) {
        const byLabel = (counts[item.category] ??= {});
        byLabel[item.label] = (byLabel[item.label] ?? 0) + 1;
      }
    }
    return Object.fromEntries(
      Object.entries(counts).map(([category, byLabel]) => [
        category,
        Object.entries(byLabel).map(([label, count]) => (count > 1 ? `${label} ×${count}` : label)),
      ])
    );
  }

  function looksCrowded(result: StyleResult): boolean {
    return result.free_space_ratio !== null && result.free_space_ratio < CROWDED_FREE_SPACE_THRESHOLD;
  }

  async function handlePreprocessDone(_job: Job) {
    for (const id of [styleJobId, ...extraStyleJobIds]) {
      if (id !== null) await waitForJobDone(id).catch(() => {}); // the /style fetch below copes either way
    }
    let fetchedStyle: StyleResult | null = null;
    if (session) {
      try {
        fetchedStyle = await api.get<StyleResult>(`/api/sessions/${session.id}/style`);
        setStyleResult(fetchedStyle);
      } catch {
        // Style/detection results are informational only — a fetch failure
        // here shouldn't block the wizard from continuing.
      }
    }
    // Only show the room-choices step when there's actually something to
    // ask about — an empty step with nothing to decide is just friction.
    const hasSomethingToAsk =
      fetchedStyle !== null &&
      (Object.keys(eligibleCategories(fetchedStyle)).length > 0 || looksCrowded(fetchedStyle));
    setStep(hasSomethingToAsk ? "room_choices" : "preferences");
  }

  function toggleReplaceCategory(category: string) {
    setReplaceCategories((prev) => {
      const next = new Set(prev);
      if (next.has(category)) next.delete(category);
      else next.add(category);
      return next;
    });
  }

  function handlePreprocessError(job: Job) {
    setError(job.error_message ?? "Could not read that photo. Please try another one.");
    setStep("image_source");
  }

  async function handleRoomChoicesSubmit() {
    if (!session || !styleResult || submitting) return;
    setSubmitting(true);
    const categories = Object.keys(eligibleCategories(styleResult));
    const replace_categories = categories.filter((c) => replaceCategories.has(c));
    const keep_categories = categories.filter((c) => !replaceCategories.has(c));
    try {
      await api.patch(`/api/sessions/${session.id}`, { keep_categories, replace_categories, reduce_crowding: reduceCrowding });
    } catch {
      // Non-fatal — worst case, generation falls back to its automatic
      // style-mismatch heuristic instead of the user's explicit choice.
    }
    setSubmitting(false);
    setStep("preferences");
  }

  async function handleGenerate(e: FormEvent) {
    e.preventDefault();
    if (!session || !preferredStyle || !budget) return;
    if (!(Number(budget) > 0)) {
      setError("Enter a budget above zero.");
      return;
    }
    setError(null);
    setSubmitting(true);
    try {
      const colors = colorsText
        .split(",")
        .map((c) => c.trim())
        .filter(Boolean);
      await api.patch(`/api/sessions/${session.id}`, {
        preferred_style: preferredStyle,
        preferred_colors: colors,
        budget: Number(budget),
      });
      const genRes = await api.post<{ job_id: number }>(`/api/sessions/${session.id}/generate`);
      setJobId(genRes.job_id);
      setStep("generating");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not start generating your design.");
      setSubmitting(false);
    }
  }

  function handleGenerateDone(_job: Job) {
    if (session) navigate(`/designs/${session.id}`);
  }

  function handleGenerateError(job: Job) {
    setError(job.error_message ?? "Something went wrong while generating your design.");
    setSubmitting(false);
    setStep("preferences");
  }

  const relevantSamples = roomType
    ? SAMPLE_ROOMS.filter((s) => s.matchesRoomType === roomType)
    : SAMPLE_ROOMS;

  const stepIndex: Record<Step, number> = {
    room_type: 0, image_source: 1, processing: 1, room_choices: 2, preferences: 3, generating: 4,
  };
  const current = stepIndex[step];

  return (
    <div className="new-design-page">
      <div className="page-head">
        <div>
          <span className="eyebrow">{home ? `New room in ${home.name}` : "New design"}</span>
          <h1>Design a <em>room</em></h1>
        </div>
      </div>

      <ol className="stepper" aria-label="Progress">
        {STEP_LABELS.map((label, i) => (
          <li
            key={label}
            className={`stepper__item${i < current ? " stepper__item--done" : ""}${i === current ? " stepper__item--current" : ""}`}
            aria-current={i === current ? "step" : undefined}
          >
            <span className="stepper__bar" />
            <span className="stepper__label">
              {i < current ? <Icon name="check" size={14} /> : <span className="num" aria-hidden="true">{i + 1}</span>}
              <span>{label}</span>
            </span>
          </li>
        ))}
      </ol>

      {error && (
        <div className="auth-form__error" role="alert">
          <Icon name="alert" size={16} />
          {error}
        </div>
      )}

      {step === "room_type" && (
        <form onSubmit={handleCreateSession} className="wizard-step">
          <h2>What room is this?</h2>
          <p className="wizard-step__hint">We use the room type to decide which kinds of furniture it needs.</p>
          <fieldset style={{ border: 0, padding: 0, margin: 0 }}>
            <legend className="visually-hidden">Room type</legend>
            <div className="room-type-grid">
              {ROOM_TYPES.map((rt) => (
                <label key={rt.value} className={roomType === rt.value ? "selected" : ""}>
                  <input
                    type="radio"
                    name="room_type"
                    value={rt.value}
                    checked={roomType === rt.value}
                    onChange={() => setRoomType(rt.value)}
                  />
                  <span className="choice-card__icon">
                    <Icon name={ROOM_TYPE_META[rt.value].icon} size={20} />
                  </span>
                  {rt.label}
                </label>
              ))}
            </div>
          </fieldset>
          <div className="wizard-step__actions">
            <button type="submit" disabled={!roomType || submitting}>
              Continue
              <Icon name="arrow-right" size={16} />
            </button>
          </div>
        </form>
      )}

      {step === "image_source" && (
        <div className="wizard-step">
          <h2>Choose a room photo</h2>
          <p className="wizard-step__hint">Start from a built-in sample room, or upload a photo of your own.</p>

          <div className="notice notice--info">
            <Icon name="info" size={16} />
            <span>
              Your own photo gets real style recognition and real furniture and architecture detection.
              Detected furniture reduces the estimated free space, but nothing is placed at an exact spot:
              one photo can't measure positions. Sample rooms use labelled demo data instead.
            </span>
          </div>

          <h3>Sample rooms</h3>
          <div className="sample-room-grid">
            {relevantSamples.map((s) => (
              <button
                key={s.file}
                type="button"
                className="sample-room-card"
                onClick={() => handleUseSample(s.file)}
                disabled={submitting}
              >
                <img src={`/samples/${s.file}.jpg`} alt="" loading="lazy" />
                <strong>{s.label}</strong>
                <span>{s.description}</span>
              </button>
            ))}
          </div>

          <h3>Or upload your own photo</h3>
          <div className="room-dimensions-input">
            <label>
              Room width (cm)
              <input
                type="number"
                inputMode="numeric"
                min={50}
                max={3000}
                value={roomWidthCm}
                onChange={(e) => setRoomWidthCm(e.target.value)}
                placeholder="e.g. 400"
              />
            </label>
            <label>
              Room length (cm)
              <input
                type="number"
                inputMode="numeric"
                min={50}
                max={3000}
                value={roomLengthCm}
                onChange={(e) => setRoomLengthCm(e.target.value)}
                placeholder="e.g. 500"
              />
            </label>
          </div>
          <p className="wizard-step__hint">
            Optional, but without both you'll get a style prediction only: a layout needs the room's size.
          </p>
          <label
            className={`dropzone${dragOver ? " dropzone--over" : ""}${previewUrl ? " dropzone--has-preview" : ""}`}
            onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
            onDragLeave={() => setDragOver(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDragOver(false);
              const f = e.dataTransfer.files?.[0];
              if (!f) return;
              if (/^image\/(jpeg|png|webp)$/.test(f.type)) {
                setError(null);
                setSelectedFile(f);
              } else setError("That file isn't a JPEG, PNG or WebP photo.");
            }}
          >
            {previewUrl ? (
              <img className="dropzone__preview" src={previewUrl} alt="Preview of the photo you chose" />
            ) : (
              <span className="dropzone__icon">
                <Icon name="upload" size={22} />
              </span>
            )}
            <strong>{selectedFile ? selectedFile.name : "Drop a room photo here, or click to choose"}</strong>
            <small>{selectedFile ? "Click or drop another photo to replace it" : "JPEG, PNG or WebP"}</small>
            <input type="file" accept="image/jpeg,image/png,image/webp" onChange={handleFileChange} />
          </label>
          {selectedFile && (
            <label className="dropzone dropzone--extra">
              <span className="dropzone__icon">
                <Icon name="layers" size={20} />
              </span>
              {extraFiles.length
                ? extraFiles.map((f) => f.name).join(", ")
                : `Add up to ${MAX_EXTRA_PHOTOS} more angles of the same room (optional)`}
              <small>Style and free space are judged from all photos; the main photo is the one redesigned.</small>
              <input type="file" accept="image/jpeg,image/png,image/webp" multiple onChange={handleExtraFilesChange} />
            </label>
          )}
          <div className="wizard-step__actions">
            <button type="button" onClick={handleUploadClick} disabled={!selectedFile || submitting}>
              {submitting ? "Uploading…" : "Upload and continue"}
              {!submitting && <Icon name="arrow-right" size={16} />}
            </button>
          </div>
        </div>
      )}

      {step === "processing" && jobId !== null && (
        <div className="wizard-step">
          <h2>Reading your room</h2>
          <p className="wizard-step__hint">
            Detecting furniture, walls, windows and doors, and recognising the style
            {extraStyleJobIds.length > 0 && ` across ${extraStyleJobIds.length + 1} photos`}.
          </p>
          {extraUploadNote && (
            <div className="notice notice--warn" role="status">
              <Icon name="alert" size={16} />
              <span>{extraUploadNote}</span>
            </div>
          )}
          {isSampleRoom && (
            <div className="sample-room-badge">
              <Icon name="info" size={16} />
              <span>Sample room: using its labelled demo data.</span>
            </div>
          )}
          {scanPhoto && (
            <div className="scan-stage" aria-hidden="true">
              <img src={scanPhoto} alt="" />
              <span className="scan-grid" />
              <span className="scan-line" />
              <span className="scan-corner scan-corner--tl" /><span className="scan-corner scan-corner--tr" />
              <span className="scan-corner scan-corner--bl" /><span className="scan-corner scan-corner--br" />
            </div>
          )}
          <JobProgress jobId={jobId} onDone={handlePreprocessDone} onError={handlePreprocessError} />
        </div>
      )}

      {step === "room_choices" && styleResult && (
        <div className="wizard-step">
          <h2>Your existing furniture</h2>
          <p className="wizard-step__hint">
            Tell us what to do with what's already in the room. We only recommend new items where you want them.
          </p>
          {Object.entries(eligibleCategories(styleResult)).map(([category, labels]) => (
            <div key={category} className="room-choice room-choice--in">
              <div className="room-choice__label">
                <strong>{labels.join(", ")}</strong>
                <small>{category}</small>
              </div>
              <div className="segmented" role="radiogroup" aria-label={`What to do with ${labels.join(", ")}`}>
                <label>
                  <input
                    type="radio"
                    name={`category-${category}`}
                    checked={!replaceCategories.has(category)}
                    onChange={() => replaceCategories.has(category) && toggleReplaceCategory(category)}
                  />
                  Keep it
                </label>
                <label>
                  <input
                    type="radio"
                    name={`category-${category}`}
                    checked={replaceCategories.has(category)}
                    onChange={() => !replaceCategories.has(category) && toggleReplaceCategory(category)}
                  />
                  Get something new
                </label>
              </div>
            </div>
          ))}
          {looksCrowded(styleResult) && (
            <label className="switch">
              <input
                type="checkbox"
                checked={reduceCrowding}
                onChange={(e) => setReduceCrowding(e.target.checked)}
              />
              <span className="switch__track" aria-hidden="true" />
              This room looks quite crowded: recommend fewer new items
            </label>
          )}
          <div className="wizard-step__actions">
            <button type="button" onClick={handleRoomChoicesSubmit} disabled={submitting}>
              Continue
              <Icon name="arrow-right" size={16} />
            </button>
          </div>
        </div>
      )}

      {step === "preferences" && (
        <form onSubmit={handleGenerate} className="wizard-step">
          <h2>Your preferences</h2>
          <p className="wizard-step__hint">Recommendations are scored on these, plus the room's free space.</p>
          {!isSampleRoom && !hasKnownDimensions && (
            <div className="wizard-step__honesty-note">
              <Icon name="alert" size={16} />
              <span>
                No room dimensions were given, so generating a layout will fail with a clear message. You'll
                still see a real style prediction. Go back and enter dimensions, or pick a sample room, to see
                the full pipeline.
              </span>
            </div>
          )}
          {!isSampleRoom && hasKnownDimensions && (
            <div className="notice notice--info">
              <Icon name="info" size={16} />
              <span>
                Detected furniture reduces the free space we plan around, but nothing is placed at an exact spot:
                one photo can't measure positions.
              </span>
            </div>
          )}
          {styleResult && (
            <div className="notice notice--info room-condition">
              <Icon name="ruler" size={16} />
              <span>{styleResult.room_condition}</span>
            </div>
          )}
          {styleResult && <DetectedObjectsPanel detected={styleResult.detected_objects} photoCount={styleResult.photo_count} />}

          <fieldset style={{ border: 0, padding: 0, margin: "24px 0 16px" }}>
            <legend style={{ fontSize: 14, fontWeight: 500, color: "var(--vd-ink-soft)", padding: 0 }}>Preferred style</legend>
            <StyleQuiz onSuggest={setPreferredStyle} />
            <div className="style-grid">
              {STYLES.map((s) => (
                <label key={s} className={`choice-card${preferredStyle === s ? " selected" : ""}`}>
                  <input
                    type="radio"
                    name="preferred_style"
                    value={s}
                    checked={preferredStyle === s}
                    onChange={() => setPreferredStyle(s)}
                    required
                  />
                  {s}
                </label>
              ))}
            </div>
          </fieldset>
          <label>
            Preferred colours
            <input
              type="text"
              value={colorsText}
              onChange={(e) => setColorsText(e.target.value)}
              placeholder="e.g. white, natural wood"
              aria-describedby="colors-hint"
            />
            <span id="colors-hint" className="field__hint">Separate colours with commas.</span>
          </label>
          {session && (
            <BudgetPicker
              sessionId={session.id} style={preferredStyle} currency={session.currency}
              homeId={home?.id ?? null} value={budget} onChange={setBudget}
            />
          )}
          <div className="wizard-step__actions">
            <button type="submit" disabled={!preferredStyle || !budget || submitting}>
              <Icon name="sparkle" size={16} />
              {submitting ? "Starting…" : "Generate my design"}
            </button>
          </div>
        </form>
      )}

      {step === "generating" && jobId !== null && (
        <div className="wizard-step">
          <h2>Generating your design</h2>
          <p className="wizard-step__hint">
            Scoring furniture, then placing it with the layout optimiser. This usually takes under a minute.
          </p>
          <JobProgress jobId={jobId} onDone={handleGenerateDone} onError={handleGenerateError} />
        </div>
      )}
    </div>
  );
}
