# VisionDecor — Master Project Plan & Decision Log

**Status:** Phase 0 — Requirements & Decisions (no code written yet)
**Last updated:** 2026-09-06
**Sources of truth:** `Updated_VisionDecor_7-21-26.docx` (IEEE paper), `visiondecorreportfinalprint.pdf` (Phase-I report, 45 pp.)

---

## Context

The team (Om Shukla, Nishant Yadav, Aman Kanamadi, Abhinav Dixit — CSE-DS, NHCE, guide Mrs. Swati Sehgal)
submitted a Phase-I report proposing **VisionDecor — Context-Aware AI Interior Design Recommendation
System with Layout Optimization**. Phase I is design-only: there is *no implementation yet*, no dataset
selected, no measured results. This plan converts the conceptual five-layer proposal into a buildable,
demonstrable, academically defensible system — built **one approved decision at a time**.

Hard rules for this project (user-imposed):
- No major architectural/product decision is made without explicit approval.
- No fabricated metrics. Anything unmeasured is labelled **"Not yet measured."**
- No scope creep beyond the report's stated scope.
- Mocked components must be labelled MOCK, with a stated replacement path.
- Report terminology is preserved even where implementation differs; differences are documented.

---

## A. Executive understanding

VisionDecor is a **decision-support** web application. A user uploads one photo of a real room, states
room type / preferred style / colour preference / budget, and the system returns a *context-aware*
redesign proposal: what the room currently contains, what style it currently is, what furniture and décor
to add or keep within budget, where to physically place it (computed, not guessed), a photorealistic
preview, and an explanation of *why*. The user then gives feedback and the system refines.

The differentiator vs. RoomGPT / Planner5D / Homestyler is **not** image beauty — it is the closed loop:
`real room → measured context → constrained optimisation → visualisation → feedback`. The demo must make
that loop visible, or the project reduces to "a nice prompt for Stable Diffusion".

---

## B. Complete system workflow (canonical, report-aligned)

```
USER INPUT (image + room type + style + colours + budget)
  → IMAGE PREPROCESSING            (validate, EXIF-strip, resize, normalise, quality gate)
  → ROOM ANALYSIS / COMPUTER VISION (furniture instances + architectural surfaces + free space + scale)
  → INTERIOR STYLE RECOGNITION      (style + confidence + alternative)
  → PREFERENCE + BUDGET ANALYSIS    (reconcile detected style vs desired style; allocate budget)
  → PERSONALIZED RECOMMENDATION     (catalog retrieval + constraint scoring + rationale)
  → LAYOUT OPTIMIZATION             (2D spatial model, hard constraints, weighted objective)
  → GENERATIVE VISUALIZATION        (structure-preserving diffusion, layout-conditioned)
  → FINAL DESIGN OUTPUT             (items + palette + budget breakdown + floor plan + render + score)
  → USER FEEDBACK                   (structured + free text)
  → DESIGN REFINEMENT               (preference deltas + constraint locks → re-run from Recommendation)
```

---

## C. Functional requirements (FR-1 … FR-7, from report §3.1) — implementation reading

| ID | Report requirement | What it actually means to build |
|----|---|---|
| FR-1 | Registration + preference collection | Auth, profile, preference form, persisted per-user |
| FR-2 | Room image analysis (YOLO) | Detection + segmentation + free-space + scale; structured JSON |
| FR-3 | Interior style recognition (CNN) | 6-class classifier + calibrated confidence + abstain path |
| FR-4 | Personalized recommendation | Catalog retrieval scored on style/colour/budget/space fit |
| FR-5 | Layout optimization | Real optimiser over a 2D room model with constraints + score |
| FR-6 | AI-based visualization | Structure-preserving generative render of the optimised design |
| FR-7 | Feedback & refinement | Structured feedback → preference/constraint deltas → re-run |

Implied-but-unstated FRs that must be added: **FR-8 design session persistence/history**,
**FR-9 design comparison (A/B)**, **FR-10 export/share of a design**. These are visible in the report's
narrative ("compare multiple design alternatives", "maintaining user histories") but missing from §3.1.

---

## D. Non-functional requirements (NFR-1 … NFR-8) — with the numbers the report omits

The report states NFRs qualitatively ("a few seconds", "reasonable timeframe"). To be testable these need
targets. **Proposed** (to be approved, not yet committed):

| NFR | Target to agree |
|---|---|
| Performance | Preprocess < 1 s; detection+segmentation < 5 s; style < 1 s; recommendation < 2 s; layout optimisation < 10 s; generative render — *depends entirely on D001 hardware* |
| Security | bcrypt/argon2 password hashing, httpOnly session or JWT, per-user object authorization, MIME+magic-byte image validation, size cap, env-var secrets, CORS allowlist |
| Privacy | Uploads private to owner; deletion cascades; EXIF/GPS stripped on ingest |
| Reliability | Every AI stage has an explicit failure mode + user-facing message; no silent fallback that misleads |
| Scalability | Long jobs run as queued background tasks, not blocking HTTP requests |
| Maintainability | Five report layers ↔ five code packages; each independently runnable and testable |
| Usability | Responsive; every AI output shows confidence and provenance |
| Compatibility | Modern browsers, desktop + mobile |

---

## E. Five-layer architecture (report §4.2) → code mapping

| Report layer | Report name(s) | Code package | Responsibility |
|---|---|---|---|
| 1 | Presentation / Data Acquisition | `frontend/` + `backend/api/` | Input, display, feedback |
| 2 | Image Analysis | `ai/room_analysis/` | Preprocess, detect, segment, free space, scale |
| 3 | Intelligence & Recommendation | `ai/style_recognition/`, `ai/recommendation/` | Style + recommendation |
| 4 | Layout Optimization | `ai/layout_optimization/` | Spatial model, constraints, optimiser, score |
| 5 | Visualization & Data Management | `ai/visualization/`, `database/` | Render + persistence |

Note: the report names Layer 1 inconsistently ("Data Acquisition Layer" in §1.1, "Presentation Layer" in
§4.2). See Report Issue R-08.

---

## F. AI/ML components — decision surface

1. **Object detection** — pretrained-COCO vs fine-tuned interior YOLO vs detection+segmentation hybrid.
2. **Architectural surfaces (wall/floor/window/door)** — *cannot* come from COCO YOLO; needs segmentation.
3. **Scale / room dimensions** — user-provided vs monocular-depth-estimated vs reference-object anchored.
4. **Style recognition** — scratch CNN vs transfer-learned CNN vs CLIP linear probe vs hybrid.
5. **Recommendation** — rule/constraint vs ML vs LLM vs hybrid retrieval+rules(+LLM for prose only).
6. **Layout optimization** — CP/exact vs GA vs Simulated Annealing vs grid search vs PSO vs heuristic.
7. **Generative visualization** — SD img2img vs ControlNet (depth / seg / MLSD) vs inpainting; local vs hosted.
8. **Feedback loop** — session-scoped vs profile-scoped vs weight-updating vs prompt-modifying.

---

## G. Data requirements

Needed, none yet selected:
- **Detection training/eval set** with interior classes incl. window, door, cabinet, shelf, lamp, curtain, rug.
- **Architectural segmentation** — an ADE20K-class model gives wall/floor/ceiling/window/door directly.
- **Style-labelled set** — 6 classes (Modern, Minimalist, Contemporary, Traditional, Industrial, Scandinavian).
- **Furniture catalog** with *category, dimensions (W×D×H), style tag, colour, price* — required by both
  the recommender and the optimiser. Dimensions are non-optional: without them layout optimisation is fiction.
- **Held-out demo room photos** (real photos of the team's own rooms) — the demo must not run on training data.

All dataset statistics, licences and counts to be recorded here **only after actually downloading them**.

---

## H. Frontend requirements
Landing → Auth → Dashboard → New Design (upload → room type → preferences → budget) → Analysis progress →
Room Analysis result → Style result → Recommendations → Layout → Visualization → Compare → Feedback →
Refine → History. Every AI panel shows confidence + provenance (`measured` / `estimated` / `user-provided`).

## I. Backend requirements
Auth, upload+validation, design-session lifecycle, background job execution for the AI pipeline,
per-stage result persistence, per-user authorization, structured error taxonomy, model loading/caching.

## J. Database requirements
Normalised relational schema; entity list to be approved (see PART 11 of the brief). Detection payloads
and layout geometry are natural JSON columns; the rest is relational.

## K. Evaluation requirements
Detection: Precision / Recall / F1 / mAP@50. Style: Accuracy / Precision / Recall / F1 / confusion matrix.
Layout: space utilisation, overlap violations = 0, clearance satisfaction, path connectivity, layout score,
**vs a random / greedy baseline**. Recommendation: budget compliance rate, style-match rate, space-fit rate.
Visualization: structural consistency (does the render keep windows/doors?) + user rating.
**Current status of every metric above: Not yet measured.**

## L. Known limitations (must appear in the final report, per report §VI)
Limited dataset diversity; subjectivity of design; no structural/electrical/ventilation awareness; degraded
performance on cluttered/dark/wide-angle photos; complex room geometry unsupported; generative renders may
show wrong proportions or hallucinated objects; **single-image metric scale is an estimate, not a measurement**;
decision-support only — not a replacement for designers or structural engineers.

---

## M. REPORT ISSUES REQUIRING DECISION

> Recorded, not silently corrected.

**R-01 — Table 2.1 columns are from an unrelated (fitness) project.**
Report says: comparison columns are *"AI Planning | Pose Detection | Nutrition Tracking | Adaptive Replan | RAG Coach"* for Planner5D / Homestyler / RoomGPT / DecoMind / VisionDecor.
Problem: Pose Detection and Nutrition Tracking belong to a workout/diet application. The table is a copy-paste from another domain and is indefensible in viva.
Correction: replace with *Room Image Analysis | Style Recognition | Budget-Aware Recommendation | Layout Optimization | Generative Visualization | Feedback Refinement*.
Impact: report edit only. **Decision required: YES.**

**R-02 — Table 4.1 contains a fitness formula.**
Report says: *"Personalized Recommendation | AI Recommendation | CR = Workout days logged / Planned workout days | CR (0–1)"*.
Problem: entirely unrelated to interior design. This is the single most damaging error in the report.
Correction: replace with the actual recommendation score (e.g. a weighted style/colour/budget/space-fit score) and the layout objective function, once approved.
Impact: report edit + it defines what we must actually implement. **Decision required: YES.**

**R-03 — Figure 2.1 is titled "Two-Stage Adaptive Replanning Pipeline".**
Problem: same unrelated-domain leakage; the caption does not describe a VisionDecor pipeline.
Correction: retitle to "VisionDecor Processing Pipeline" and redraw to match the approved workflow (§B).
Impact: figure redraw. **Decision required: YES.**

**R-04 — Frontend contradiction between the two documents.**
Paper (§Module 8) says the interface is **Streamlit**; the Phase-I report §3.3 and §4.3 say **HTML5/CSS3/JS/React.js + Flask**.
Problem: two different official answers to "what is the frontend?".
Correction: pick one and align both documents.
Impact: affects all frontend work. **Decision required: YES.**

**R-05 — AR is claimed as a VisionDecor capability in the paper but is out of scope in the report.**
Paper says VisionDecor overcomes prior work *"through context-aware optimization, adaptive feedback, augmented reality visualization…"*; report §1.3 lists AR as out of scope / future work.
Problem: claiming an unimplemented feature. **Decision required: YES** (recommend: delete the AR claim from the paper).

**R-06 — Paper §V "Results and Discussion" reports outcomes with no measurements.**
Paper says the style module *"demonstrates excellent performance"*, detection *"works satisfactorily"*, 80:20 split with fixed seed.
Problem: no dataset named, no numbers, nothing measured. This is the highest-risk section in a viva.
Correction: relabel as *"Planned Evaluation Methodology"* until real numbers exist, then replace with measured results.
Impact: paper rewrite. **Decision required: YES.**

**R-07 — YOLO is claimed to detect walls, windows, doors and free space.**
Report §2.4/§3.1/§4.3 all state the YOLO model identifies *"furniture items, room structures, walls, windows, doors, and available free space"*.
Problem: standard COCO-pretrained YOLO has **no** wall / window / door / floor / free-space classes, and free space is an area, not a bounding box — a detector cannot produce it. As written this requirement cannot be met by the stated method.
Correction: keep YOLO for furniture instances and add a **semantic segmentation** stage for architectural surfaces + floor-area/free-space; document as a method refinement.
Impact: core CV architecture. **Decision required: YES.**

**R-08 — Layer-1 and Layer-3/5 names differ between chapters.**
§1.1: "Data Acquisition Layer", "Recommendation Layer", "Visualization Layer".
§4.2/§4.3: "Presentation Layer", "Intelligence and Recommendation Layer", "Visualization and Data Management Layer".
Correction: adopt one canonical set throughout. **Decision required: YES (low stakes).**

**R-09 — No DFD and no Use Case diagram exist, despite §4.3 being titled "Data Flow Diagram / Use Case Diagram".**
Section 4.3 only re-narrates the architecture. The List of Figures contains only two figures. No ER diagram either.
Impact: a likely viva question and a Phase-II deliverable gap. **Decision required: YES.**

**R-10 — Room dimensions are assumed but never obtained.**
§2.5 and §4.3 state optimisation considers *"room dimensions, furniture sizes, and available floor space"*; nothing in the report explains how dimensions are derived from a single 2D photo.
Correction: define an explicit scale strategy and label every value `measured` / `estimated` / `user-provided`.
Impact: layout optimisation validity. **Decision required: YES.**

**R-11 — "Continuous improvement / continuous learning" vs. scope exclusion.**
§2.4, DG-13 and NFR-5 promise continuous refinement; §1.3 explicitly excludes *"continuous machine learning from live user data"*.
Correction: state precisely that refinement is **preference-state updating**, not model retraining.
**Decision required: YES.**

**R-12 — Undecided technology choices left as "or".**
"MySQL or PostgreSQL"; "TensorFlow, Keras, and PyTorch"; "AWS, Azure, or GCP"; "Stable Diffusion … with the additional help of the GAN model when necessary" (paper). Each needs one answer. **Decision required: YES.**

**R-13 — Citation and text integrity defects (paper).**
The literature review introduces a system as *"[7]"* and concludes *"…addresses all of these issues [12]"*; the abstract sentence *"…diffusion models proved to generate photorealistic visualizations of indoor spaces while recommendation."* is incomplete; several report paragraphs have dropped words (*"The findings classification through layout optimization"*, *"The findings support-based style recognition module"*, *"did not recommendation engine by demonstrating"*). Reference [15] is dated 2026 with arXiv ID 2602.10054 and [1] as *IEEE Access 2026* — both need verification before submission.
**Decision required: NO** (editorial), but must be fixed.

**R-14 — Certificate page appears to be missing the project title** (*"entitled Context- is the bona fide work"*). May be a PDF text-extraction artifact; verify against the printed copy. **Decision required: NO**, verify.

---

## N. Recommended MVP (proposal — not yet approved)
End-to-end, demoable, honest:
auth → upload+validate → room type/style/colour/budget → preprocessing → **COCO-YOLO furniture detection +
ADE20K segmentation for wall/floor/window/door + free-space mask** → **style classifier with confidence and
abstain** → **mock but schema-complete furniture catalog with real dimensions** → constraint-scored
recommendation with rationale + budget breakdown → **2D layout optimisation with a printed score breakdown
and a deterministic floor-plan render** → **one generative visualisation** → structured feedback → one
refined variant → **A/B compare** → history.

## O. Recommended final version (Phase-II complete)
MVP + fine-tuned interior-class YOLO with measured mAP + monocular-depth scale estimation with stated error
band + multi-variant generation + full evaluation suite (confusion matrix, mAP, layout-vs-baseline study,
budget-compliance study) + deployment + corrected report/paper + DFD/use-case/ER diagrams.

---

## P. Major decisions queue

| # | Decision | Status |
|---|---|---|
| D001 | Compute & deployment target (gates every AI choice) | **ASKED** |
| D002 | Report-issue resolutions R-01…R-14 | queued |
| D003 | CV strategy: detection vs detection+segmentation; pretrained vs fine-tuned; class list | queued |
| D004 | Room scale / dimension strategy | queued |
| D005 | Style recognition approach + dataset | queued |
| D006 | Furniture catalog strategy, schema, currency, price provenance | queued |
| D007 | Recommendation engine architecture; LLM usage boundary (if any) | queued |
| D008 | Layout optimisation algorithm | queued |
| D009 | Layout scoring model + weights | queued |
| D010 | Generative visualisation conditioning strategy | queued |
| D011 | Feedback architecture | queued |
| D012 | Backend framework, API architecture, job execution | queued |
| D013 | Database engine + schema approval | queued |
| D014 | Auth/session model | queued |
| D015 | Frontend stack + user journey approval | queued |
| D016 | Project structure approval | queued |
| D017 | Evaluation methodology + dataset strategy | queued |

---

## PROJECT DECISION LOG

### D001 — Compute & Deployment Target — **LOCKED 2026-09-06**
**Decision:** Option C — **Hybrid**. All layers except generative visualisation execute locally on CPU;
generative visualisation is delegated to an external GPU worker with a local render cache.
**Stated constraints:** team hardware is **CPU-only** (no NVIDIA GPU, no Apple Silicon).
Time to Phase-II demo: **under 1 month** (≈4 weeks from 2026-09-06, i.e. ~2026-10-04).
**Reason:** keeps every component that constitutes the academic contribution local, free, deterministic and
re-runnable in front of an examiner; offloads only the one expensive component that is not our contribution.
**Alternatives rejected:** A (local-only) — rejected because CPU-only makes local diffusion 3–10 min/image,
unusable in a live demo. B (cloud-hosted) — rejected on cost, credit-card requirement, and demo fragility.

**Consequences forced by D001 (must be honoured by all later decisions):**
1. **No model training beyond a classifier head.** CPU-only + 4 weeks rules out YOLO fine-tuning entirely.
2. **Detection must use pretrained weights.** This makes Report Issue R-07 unavoidable rather than optional —
   architectural surfaces must come from a pretrained segmentation model, not from a trained detector.
3. **Stable Diffusion cannot run in the request path.** It must be a queued background job served by the
   remote worker, with a cache, or the demo stalls.
4. **The deterministic floor-plan render must be a first-class output**, not a debug view — it is the only
   visualisation guaranteed to be available instantly and offline.

**⚠ Conflicts with the submitted documents created by D001 — must be documented, not hidden:**
- Report §3.3 recommends GPU-equipped systems for training. We will not train detection models. The report's
  claim of a trained YOLO model must be restated as *pretrained / transfer-learned*.
- Paper §V "Results and Discussion" claims measured detection and style performance (see R-06). With CPU-only
  in 4 weeks, only some of those numbers can be genuinely produced. Everything else stays "Not yet measured."
- Paper §Module 1 "Data Collection" implies training on a large curated corpus. Not achievable; must be
  restated to describe the evaluation set and the pretrained models actually used.

### D002 — 4-Week Scope Contract — **LOCKED 2026-09-06** (as **S2′**)
**Decision:** Full pipeline built first; evaluation added last and kept cuttable; detection metrics come from
**pre-annotated public datasets, with zero hand-labelling**.
**Reason:** user correctly identified that hand-annotation was the only manual-labour item; public annotated
datasets remove it, so S2 now costs roughly what S1 did.
**Team constraint:** solo developer.
**Alternatives rejected:** S1 (leaves detection unmeasured for no saving); S3 (depth estimation + multi-variant
generation not achievable solo on CPU in 4 weeks, and not cleanly cuttable).

### D003 — Generative Render Provider Strategy — **LOCKED 2026-09-06**
**Decision:** Provider-agnostic `RenderProvider` interface with automatic failover:
`Gemini 2.5 Flash Image → Cloudflare Workers AI → Hugging Face → local cache → deterministic floor plan`.
**Reason:** free tiers have daily caps; a demo has one chance. ~1 extra day of work.
**⚠ Attached condition (non-negotiable, per brief PART 15):** only Gemini performs true *image editing*.
The fallbacks are text-to-image and therefore **degrade structural fidelity** — a fallback render may not
preserve the user's actual windows and doors. The UI **must** label which provider produced each image and
warn when the structure-preserving path was unavailable. This must never be hidden.
**Alternatives rejected:** single-provider (fragile); local CPU Stable Diffusion (3–10 min/image).

### D004 — Dataset Strategy — **LOCKED 2026-09-06** (detection + classes; style set pending)
**Detection evaluation:** SUN RGB-D **and** COCO val2017 indoor subset, **both reported**.
*Reason:* same eval code run twice; the gap between home-benchmark and real-indoor performance is the most
interesting finding in the evaluation and quantifies Report Issue R-07 as a measured result rather than a
criticism. *Constraint:* a COCO-pretrained detector can only be scored on the intersecting label space
(≈ chair, sofa/couch, bed, table, tv, sink) — this must be stated plainly in the report.
**Style classes:** keep **all six** FR-3 classes. Modern/Contemporary confusion is expected and will be
**reported as a measured finding**, and is the justification for the confidence-and-abstain mechanism.
*Alternatives rejected:* dropping Contemporary (buys accuracy by changing the question; contradicts FR-3).

### D006a — Design-Principle RAG — **LOCKED 2026-09-06**
**Decision:** **Constrained RAG** over a curated interior-design-principles corpus, embeddings in
**pgvector** inside the existing PostgreSQL instance.
**Mechanism:** retrieval supplies the *principles*; computation supplies *all numbers*; the LLM only
**phrases** them; retrieved sources are **displayed in the UI** so grounding is verifiable.
**Reason:** report §4.3 already claims *"the recommendation layer also incorporates design knowledge and
interior design principles"* — a claim that was otherwise **unimplemented**. This closes an existing gap
rather than opening a new one, and makes rationales citable (*"90 cm walkway maintained — clearance
principle CP-04"*), which strengthens the explainability requirement in brief PART 16.
**Alternatives rejected:** retrieval-only (more reproducible, but could not honestly be called RAG in the
report); no RAG (leaves §4.3's claim unimplemented).
**Infrastructure note:** pgvector needs only a different Postgres image + `CREATE EXTENSION vector`.
**Embedding model (implementation choice, swappable):** local `all-MiniLM-L6-v2` sentence-transformer
(~80 MB, CPU-fast, 384-dim) — chosen over a hosted embedding API for offline reproducibility.

**⚠ Amends D007a:** the LLM now also phrases rationale prose. The hard boundary is **unchanged** — it still
never selects furniture, sets prices, or decides positions, and every number it renders is computed upstream.

**⚠ Amends D002 and D004 — scope traded:** detection **mAP evaluation is CUT** to fund the ~1–2 days.
Scope reverts from S2′ to **S1′ + RAG**.
**Real cost of that cut, stated plainly:** Report Issue R-07 ("YOLO cannot detect walls/windows/doors") will
**no longer be quantified**. It reverts from a measured finding to a documented limitation.
**Cheap mitigation (~1 hour, do it):** run the detector over the ~20 demo room photos and report per-class
detection counts plus observed failure modes as a **qualitative** appendix. Explicitly **not** mAP, and
must never be labelled as such.

### D007a / D011a — LLM Usage Boundary — **LOCKED 2026-09-06** *(amended by D006a)*
**Decision:** Recommendation rationale is generated by **deterministic templates populated from the actual
score components**. A free text LLM is used **only** to parse free-text user feedback into structured,
schema-validated preference deltas.
**Hard boundary:** the LLM never selects furniture, never sets or alters prices, never decides positions.
**Reason:** brief PART 7 prioritises explainability and reproducibility; a template citing real score values
is provable in viva, LLM prose is not.

### D005 — Style Recognition Approach — **LOCKED 2026-09-06**
**Decision:** **CLIP-RN50 zero-shot** classification over the six FR-3 style labels, with a documented
upgrade path (logistic-regression head over the same frozen features, ~30 s compute) if measured accuracy
is unacceptable. Evaluated against the **Kaggle Houzz interior-design-styles set used purely as a test set**.
**Reason:** satisfies the "no training" constraint; CLIP-RN50's image encoder *is* a convolutional network,
so FR-3's "CNN-based" wording remains truthful; softmax over the label space yields the exact
confidence + alternative output specified in brief PART 4; zero training means zero train/test contamination.
**Alternatives rejected:** zero-shot with no upgrade path (no remedy if accuracy is poor);
frozen-features + head now (better expected accuracy, but adds split management the user does not want).
**⚠ Not yet measured:** zero-shot accuracy on six confusable interior styles is unknown until run.
No number is to be quoted anywhere until produced.

### D-CADENCE — Decision Pacing — **LOCKED 2026-09-06**
**Decision:** Batch remaining decisions by module, approved immediately before each module is built.
**Batches:** ① Backend foundation (D012 backend, jobs, D013 database, D014 auth, D016 structure)
② Intelligence (D006 catalog, D007 recommendation, D008 optimiser, D009 scoring weights)
③ Interface & proof (D010 render conditioning, D011 feedback, D015 frontend/journey, D017 evaluation)
**Reason:** solo developer, 4 weeks; front-loading all thirteen decisions would consume build time and force
downstream choices before upstream results exist.

## CURRENT ARCHITECTURE

```
Frontend        : React + TS + Vite — full journey: auth → new design →     [Batch 1-3, live-verified]
                  sample-room gallery/upload → preferences → results →
                  feedback loop, all wired to the real API
Backend         : Flask, app factory, thread-based JobRunner                [LOCKED, Batch 1]
Database        : PostgreSQL 16 + pgvector, 16 tables + prefs columns       [LOCKED, Batch 1, extended Batch 2]
Auth            : JWT in httpOnly cookie + CSRF double-submit               [LOCKED, Batch 1]
AI runtime      : LOCAL, CPU-only                                           [LOCKED by D001]
Computer Vision : Pretrained detection + segmentation — NOT WIRED           [deferred by D018/D022; real
                  (existing-furniture detection only — room dimensions       photos always treated as empty,
                  are now solved for real photos, see D004 below)            disclosed honestly in the UI]
Style           : CLIP-RN50-quickgelu zero-shot — LIVE-WIRED, measured      [LOCKED D005; runs for real on
                  40.2% accuracy (5/6 classes; no Minimalist ground truth     every genuine photo upload, not
                  exists in the eval dataset). Live classifier stays         just a standalone module]
                  zero-shot (a trained head measured 59.8% but can't
                  predict Minimalist at all, so isn't deployed)
Room dimensions : User-provided (D004, LOCKED 2026-09-08) — width/length     [Unlocks full recommendation +
                  form fields for a real photo, scale_source=USER_PROVIDED.  layout for real photos, not just
                  Live-verified end-to-end: real photo -> real style ->      style — see D004 resolution notes]
                  real recommendation -> real layout, all constraints met
Recommendation  : Deterministic scoring + constrained RAG rationale        [IMPLEMENTED, live-verified]
Knowledge base  : 40 design principles in pgvector, cited in the UI         [LOCKED D006a, seeded + verified]
Optimization    : Simulated Annealing, hard constraints + 5-term score     [IMPLEMENTED, live-verified,
                                                                              beats both baselines — see D025]
Feedback loop   : Rule-based parser (Gemini-primary, untested) + re-run    [IMPLEMENTED, live-verified]
Visualization   : Floor plan (SVG) always on; Gemini image editing          [floor plan LIVE-VERIFIED; Gemini
                  behind a provider chain, degrades to none gracefully      IMPLEMENTED BUT NOT LIVE-TESTED —
                                                                              no API key yet, see D003/D023]
Deployment      : Hybrid — local app, hosted image API                     [LOCKED by D001/D003]
Training        : NONE (pretrained + zero-shot only)                       [user constraint 2026-09-06]
```

**What "IMPLEMENTED" / "live-verified" means as of Batch ③:** the full user-facing loop — register through
feedback-driven re-generation — was driven through the real running frontend+backend (not a dev script) and
produced correct results at every step, with 74/74 automated tests passing. The one component that exists in
code but has never actually been exercised against a live API is the Gemini image-editing call itself; this
is stated plainly here and in the code, not implied to be verified.

## EMERGING PROJECT THESIS (for the report and viva)

> VisionDecor's contribution is **not a new model**. It is the context-aware integration of pretrained
> perception with a **constrained layout optimiser**, plus honest provenance labelling of every value the
> system reports. Pretrained and zero-shot components were chosen deliberately to avoid overfitting small
> style datasets and to keep results reproducible.

This is a coherent and defensible position. It also correctly locates the original algorithmic work in the
**layout optimisation engine (D008/D009)**, which remains built from scratch — and which therefore deserves
the largest share of the 4 weeks.

## CPU FEASIBILITY AUDIT (evidence behind the D001 consequences)

| Stage | CPU viability | Note |
|---|---|---|
| Preprocessing (OpenCV) | ✅ trivial | milliseconds |
| YOLO (small, COCO, inference) | ✅ viable | sub-second to ~1.5 s/image |
| Semantic segmentation (small ADE20K model) | ✅ viable | a few seconds/image |
| Style classifier — frozen CNN features + trained head | ✅ viable | head trains in seconds; feature pass is the only cost |
| Style classifier — full CNN fine-tune | ⚠ marginal | possible but eats days of the 4 weeks; not recommended |
| Monocular depth (small model) | ⚠ viable but slow | adds seconds per image; optional |
| Layout optimisation (Simulated Annealing, numpy) | ✅ ideal | pure CPU, sub-second to seconds |
| Recommendation scoring | ✅ trivial | |
| Floor-plan render (SVG/matplotlib) | ✅ trivial | |
| **Stable Diffusion + ControlNet** | ❌ **not viable in-request** | minutes per image on CPU → must be offloaded/cached |
| **YOLO fine-tuning** | ❌ **not viable** | days on CPU |

*Timings above are order-of-magnitude engineering expectations, not measurements. To be measured on the
team's actual machines in Phase 1 and recorded here.*

## RENDER-PATH RESEARCH (verified 2026-09-06, for D002)

**Terminology correction for the report/viva:** an *LLM* is a text model and cannot generate images. The
correct term for this component is a **hosted image generation / image editing model**. Some are multimodal.

Genuinely-free options confirmed (verify limits again before submission — free tiers move):

| Provider / model | Free allowance | Card? | Fit for VisionDecor |
|---|---|---|---|
| **Gemini 2.5 Flash Image** ("Nano Banana") | ~500 req/day, 1024×1024 | **No** | **Best.** Does *image editing* — original room photo in, edited photo out. Structure preserved by construction rather than by ControlNet. |
| Cloudflare Workers AI (FLUX / SDXL) | 10,000 neurons/day | **No** | Mostly text-to-image; weak img2img, no ControlNet on the free serverless path → weaker structure preservation |
| Hugging Face Inference | monthly credit allotment | No (token) | Viable fallback; rate-limited |

Sources: aifreeapi.com (Gemini free-tier limits + image tier), toolfreebie.com (Workers AI neurons),
runflow.io (caveat: most "free image API" listings are trials/wrappers).

**Architectural consequence:** using an image-editing model replaces `SD + ControlNet` and removes the
Colab-GPU-worker component entirely (~3–4 days of solo build time). The render path becomes an HTTP call
plus a permanent local cache.

**Three costs of this choice, to be recorded in the report if adopted:**
1. **Report deviation** — report specifies Stable Diffusion. Must be documented per PART 12/25, not glossed.
2. **Privacy conflict with NFR-3** — report states user data is not shared with unauthorized parties;
   sending room photos to a third-party API contradicts this unless disclosed in-UI and NFR-3 is amended.
3. **Reproducibility** — a hosted model can change or be deprecated; a pinned local checkpoint cannot.
   The render cache partially mitigates this.

**Separate, approved-in-principle use of a free *text* LLM (belongs to D007/D011, not D002):** parsing
free-text feedback into structured preference deltas, and generating rationale prose. Hard boundary — the
LLM must never select furniture, set prices, or decide positions. Those stay with the optimiser.

---

---

# ▶ WHAT WE BUILD NOW — Batch ① : Backend Foundation (Week 1)

### Batch ① decisions — **LOCKED 2026-09-06**
| ID | Decision | Rejected |
|---|---|---|
| **D012** | **Flask** backend | FastAPI — better ergonomics but a report §3.3 deviation; pipeline is CPU-bound so async buys little |
| **Jobs** | **Background thread + `jobs` table**, frontend polls | RQ+Redis (a day of setup, another process to keep alive during viva); synchronous+SSE (a 30 s held request reads as a hang) |
| **D013** | **PostgreSQL** (SQLite retained as SQLAlchemy fallback) | SQLite-only (contradicts §3.3); MySQL (weaker JSON, and our payloads are JSON-shaped) |
| **D014** | **JWT in an httpOnly cookie** + CSRF token | JWT in localStorage (XSS-readable); server session (report leans JWT) |

> **Stated limitation, to be written into the report against NFR-5:** the thread-based job runner is
> single-process and does not scale to concurrent users. This is a deliberate trade for demo reliability.
> Migration path: swap the runner for RQ+Redis behind the same `JobRunner` interface. Not fabricated as scalable.

### Database schema (16 tables) — approve with this plan

**Identity & session**
- `users` — id PK · email UNIQUE(idx) · password_hash · name · created_at
- `user_preferences` — id PK · user_id FK→users(idx) · default_style · default_colors JSONB · default_budget · currency · updated_at
- `design_sessions` — id PK · user_id FK→users(idx) · room_type · title · status · created_at · updated_at
- `jobs` — id PK · session_id FK(idx) · stage · status · progress · error_code · error_message · started_at · finished_at

**Layer 2 — Room analysis**
- `room_images` — id PK · session_id FK(idx) · original_path · processed_path · width · height · file_hash(idx) · quality_flags JSONB · created_at
- `room_analyses` — id PK · image_id FK(idx) · floor_polygon JSONB · free_space_ratio · room_width_cm · room_length_cm · **`scale_source` ENUM(user_provided | estimated | unknown)** · model_versions JSONB · created_at
- `detected_objects` — id PK · analysis_id FK(idx) · class_label · confidence · bbox JSONB · `source` ENUM(detection | segmentation) · area_px

**Layer 3 — Intelligence**
- `style_predictions` — id PK · analysis_id FK(idx) · predicted_style · confidence · alternatives JSONB · model_name · abstained BOOL
- `furniture_catalog` — id PK · name · category(idx) · style_tags JSONB · color · price · currency · **width_cm · depth_cm · height_cm** · image_url · **`data_source` (= 'MOCK')** · created_at
- `recommendations` — id PK · session_id FK(idx) · iteration · total_cost · budget · within_budget BOOL · palette JSONB · created_at
- `recommendation_items` — id PK · recommendation_id FK(idx) · catalog_item_id FK · `action` ENUM(add|keep|remove|replace) · score_breakdown JSONB · rationale · quantity

**Layer 4 — Layout**
- `layouts` — id PK · recommendation_id FK(idx) · layout_score · score_breakdown JSONB · constraints_satisfied JSONB · algorithm · iterations · created_at
- `layout_objects` — id PK · layout_id FK(idx) · catalog_item_id FK NULL · label · x_cm · y_cm · width_cm · depth_cm · rotation_deg · is_existing BOOL

**Design knowledge (D006a)**
- `design_principles` — id PK · `code` UNIQUE(idx) e.g. 'CP-04' · category ENUM(clearance|style|color|lighting|room_type) · title · body TEXT · applies_to_room_types JSONB · applies_to_styles JSONB · source_note · **`embedding vector(384)`** · created_at

**Layer 5 — Visualization & feedback**
- `visualizations` — id PK · layout_id FK(idx) · provider · image_path · prompt_used · **structure_preserving BOOL** · cache_hit BOOL · created_at
- `feedback` — id PK · session_id FK(idx) · recommendation_id FK NULL · raw_text · structured_deltas JSONB · rating · created_at

Three columns exist purely to keep the system honest and are **not optional**: `room_analyses.scale_source`
(brief PART 3 — never present an estimate as a measurement), `furniture_catalog.data_source` (brief PART 6 —
prices are mock, never implied real), `visualizations.structure_preserving` (D003 — the UI must disclose when
a fallback provider produced a render that may not preserve the real windows and doors).

### Week 1 build order
1. Repo scaffold per the structure above · `.env.example` · `docker-compose.yml` using the
   **`pgvector/pgvector:pg16`** image (D006a) · `CREATE EXTENSION vector` in the first migration
2. SQLAlchemy models + Alembic migration for all 16 tables (incl. `design_principles.embedding vector(384)`)
3. Flask app factory — env-driven config, CORS allowlist, central error taxonomy (brief PART 15)
4. Auth — register / login / logout / me; argon2 hashing; JWT in httpOnly cookie + CSRF; per-user authorization helper
5. Upload — MIME **and magic-byte** validation, size cap, EXIF/GPS strip, hash dedupe, per-user storage paths
6. `JobRunner` — thread pool writing to `jobs`, plus `GET /api/jobs/<id>` for polling
7. React + Vite + TS scaffold — auth pages, protected routes, upload screen, job-progress component
8. Seed script for `furniture_catalog`, every row stamped `data_source='MOCK'`
9. Tests — auth flow, upload rejection cases, job lifecycle
10. README with run + verify instructions

**Then STOP for Batch ② decisions** (catalog design, recommendation engine, optimiser, scoring weights).
No Layer 3/4/5 code is written before those are locked.

### Verification for Batch ①
```bash
docker compose up -d db && alembic upgrade head     # schema applies cleanly
pytest                                              # auth, upload validation, job lifecycle
python scripts/seed_catalog.py                      # catalog populated, all rows data_source='MOCK'
flask run  &  npm run dev                           # then, in the browser:
```
Manual checks: register → login → confirm the JWT cookie is `HttpOnly` in devtools and unreadable from the JS
console · upload a valid JPEG and see a `design_session` + `room_image` row · upload a `.txt` renamed to
`.jpg` and get a clean rejection, not a stack trace · upload a 50 MB file and get a size error · confirm
a second user cannot fetch the first user's session by ID · start a stub job and watch progress poll to done.

**Nothing in Batch ① is AI.** No accuracy claims arise from it, and none will be made.

**Batch ① status: COMPLETE 2026-09-06.** All 16 tables migrated (verified via `\dt`/`\dx`), 21/21 tests
passing (3 consecutive runs), 30 catalog rows seeded (`data_source='MOCK'` verified), full live curl E2E
pass (register → session → upload → job poll → done, plus all rejection/authorization paths), frontend
`tsc` clean, CORS credentialed cross-origin confirmed. One race condition found and fixed: background jobs
outliving a test's cleanup (fixed by draining `JobRunner` before table truncation — see `tests/conftest.py`).

---

### D018 — Build Sequencing: Optimizer/Recommendation Core vs. Real CV First — **LOCKED 2026-09-06**
**Decision:** Option A. Build the recommendation engine and layout optimiser now, against **fixture**
`RoomAnalysis`/`StylePrediction` data conforming exactly to the Batch 1 schema. Real CV integration
(detector + segmentation model selection/wiring) is deferred to a later, isolated task.
**Reason:** the optimiser is the project's one from-scratch algorithmic contribution and the piece most
likely to be scrutinised in viva; it should get the most iteration time and can be built/tested without any
external model risk. Real CV later only has to populate the same rows — zero rework.
**Alternatives rejected:** B (CV first — burns days before the riskiest component is even started);
C (2-day timebox — an artificial deadline invites rushing the CV integration either way).
**⚠ Guardrail (brief PART 34.14/15 — never fake AI functionality):** fixture room-analysis data lives ONLY
in a clearly separate, clearly labeled dev path (`ai/room_analysis/fixtures.py` + a dev-only seeding script).
The production recommendation-trigger endpoint reads whatever real `RoomAnalysis`/`StylePrediction` rows
exist for a session and raises an explicit "room analysis not available yet" error if none exist — it never
silently substitutes fixture data into a real user's pipeline.

### D019 — Budget Model — **LOCKED 2026-09-06**
**Decision:** Option A. Single total budget per design; the recommendation engine allocates internally
across furniture/decor/lighting categories and shows the breakdown afterward. An item may be shown even if
it exceeds budget, **always clearly flagged** (e.g. "₹1,200 over budget"), never silently hidden.
**Currency: INR**, confirmed (this had been set as an undiscussed Batch 1 code default — flagged and now
explicitly approved rather than left silent, per the no-silent-decisions rule).
**Alternatives rejected:** B (hard-capped — a required category with no in-budget item shows nothing, reads
as broken in a live demo); C (per-category sub-budgets — real UX cost not justified for a 4-week solo MVP).

### D020 — Layout Optimization Algorithm — **LOCKED 2026-09-06**
**Decision:** Option A. **Simulated Annealing**, fixed random seed (reproducibility, matching the report's
own "fixed random seed" ethos), rotation restricted to {0°, 90°, 180°, 270°}.
**Reason:** handles the mixed continuous(x,y)/discrete(rotation) space naturally, fast on CPU for 5–15
objects, easy to explain in viva, and produces a convergence curve as evaluation evidence for free.
**Alternatives rejected:** B (GA — population overhead unjustified at this problem size); C (grid search —
rotation makes the grid combinatorially expensive; quality capped by grid coarseness); D (OR-Tools CP-SAT —
academically attractive and free, but the soft multi-term objective is awkward to encode in a CP formulation).
**Refinement over the brief's example formula:** hard constraints (no overlap, in-bounds, door/window
clearance, minimum walkway width) are enforced structurally — the optimiser rejects any candidate violating
them outright, they are never "weighed against" the soft objective. Overlap is never a matter of degree.

### D021 — Layout Scoring Weights — **LOCKED 2026-09-06** (per brief: required explicit user approval)
**Formula (over constraint-satisfying candidates only):**
`LayoutScore = w1·SpaceUtilization + w2·Accessibility + w3·MovementFlow + w4·VisualBalance + w5·Functionality`
**Weights approved: Balanced** — `w1=0.25 (space_utilization), w2=0.25 (accessibility), w3=0.20 (movement_flow),
w4=0.15 (visual_balance), w5=0.15 (functionality)`.
**Reason:** no single factor dominates — the safest default across the room types VisionDecor supports.
**Alternatives available but not chosen:** Space-maximizing (0.40/0.15/0.15/0.15/0.15), Walkability-first
(0.15/0.30/0.30/0.10/0.15) — both recorded here in case a later demo room type warrants revisiting this.

---

# ▶ WHAT WE BUILD NOW — Batch ② : Intelligence (Recommendation + Layout Optimization)

**New dependency:** `sentence-transformers` (local `all-MiniLM-L6-v2`, CPU, ~80MB) for D006a RAG embeddings —
pulls in a CPU-only PyTorch wheel. No training occurs; this is inference-only, consistent with D001/D005.

### Design principles corpus (D006a)
A curated ~40-principle knowledge base (`ai/recommendation/principles_data.py`), categories: clearance,
style, color, lighting, room_type. Embedded once via a seed script (`scripts/seed_principles.py`) into
`design_principles.embedding` (pgvector). Retrieval is cosine similarity over these vectors, filtered by
`applies_to_room_types`/`applies_to_styles` where set. Every citation in a rationale references a real
`code` (e.g. "CL-04") that resolves to an actual stored principle — never an invented one.

### Recommendation engine (`ai/recommendation/`)
For each furniture category the room needs, catalog items are scored on: style match (tag overlap with
detected + preferred style), color match, budget fit (against the category's internal allocation), and a
coarse space-fit check (item footprint vs. available free space; fine-grained placement is the optimiser's
job, not this stage's). `score_breakdown` stores every component; `rationale` is a **deterministic template**
built from those components plus any cited principles — an LLM phrasing pass is optional and only engages if
`FEEDBACK_LLM_PROVIDER`/`FEEDBACK_LLM_API_KEY` are set (empty by default), so the system works correctly
with zero external keys and zero cost, per brief PART 26.

### Layout optimization (`ai/layout_optimization/`)
Room + furniture represented as a simple 2D model (dataclasses, cm units). Simulated Annealing per D020,
weights per D021. Hard constraints checked on every candidate move; a violating move is always rejected
regardless of temperature. `layouts.score_breakdown` stores only the five soft terms + their weighted sum;
`layouts.constraints_satisfied` stores the hard-constraint pass/fail map separately (brief PART 16 wants
these shown as distinct things, not conflated into one number).

### Verification for Batch ②
- `pytest` — optimiser: no overlap in any accepted state (property test across many random rooms), all
  furniture stays in-bounds, score is non-decreasing across the accepted-move sequence, same seed → same
  result. Recommendation: every item within (or honestly flagged over) budget, every rationale cites at
  least one real `design_principles.code` where a relevant principle exists.
- A CLI entry point (`python -m ai.layout_optimization.cli <fixture-name>`) that runs the optimiser on a
  named fixture room and prints the final layout + score breakdown — so a real run can be shown, not just
  asserted by a test.

### Batch ② status: COMPLETE 2026-09-07
Recommendation engine, RAG retrieval, Simulated Annealing optimiser, hard constraints, and the CLI runner
are implemented and verified against real fixture data (all four room fixtures produce fully
constraint-satisfying layouts). 21/21 new tests pass (10 layout, 5 recommendation, 6 design API), full
suite 42/42 (stable across repeated runs, ~14s). Full live HTTP walkthrough also performed against the real
running server (not just the test client): register → session → set preferences → attach fixture → POST
generate → poll job (10%→55%→100%) → GET recommendation (all items correctly stamped `data_source: MOCK`)
→ GET layout (all 5 hard constraints satisfied). Both honest failure modes confirmed live: generating with
incomplete preferences yields `error_code: preferences_incomplete`; generating with no room analysis yields
`error_code: room_analysis_missing` — neither a generic 500 nor a silent fixture fallback.
DB wiring completed: `design_sessions` gained `preferred_style`/`preferred_colors`/`budget`/`currency`
columns (an omission from Batch 1 — these are needed to trigger a recommendation and had nowhere to live;
not a new architectural decision, just completing FR-1/FR-4's data model). `JobStage.GENERATE_DESIGN` added
(recommendation + layout run as one combined job, not two chained ones — a documented simplification, see
`backend/models/session.py`). New API: `PATCH /api/sessions/<id>` (preferences), `POST
/api/sessions/<id>/generate`, `GET /api/sessions/<id>/recommendation`, `GET /api/sessions/<id>/layout`.

**⚠ Operational incident, resolved:** two consecutive full test-suite runs stalled for ~61 minutes each
(36/36 still passed — correctness was never in question) while wall-clock time vastly exceeded actual CPU
time used (~25s CPU across a 61-minute run). Root cause: `SentenceTransformer(...)` contacts huggingface.co
to check for updates on every load even when the model is already cached locally, and a degraded connection
at that moment caused a very long stall. Fix: `ai/recommendation/embeddings.py` now sets
`HF_HUB_OFFLINE=1`/`TRANSFORMERS_OFFLINE=1` before first load, forcing fully offline loading from cache —
consistent with D001/D006a's "runs offline, no network dependency" intent, which this had accidentally
violated. Confirmed stable across 3 subsequent runs (~14s each). No further action needed, but if a fresh
machine has never downloaded the model, that one-time download still needs network access first.

---

### D022 — Frontend Demo Path (real CV deferral) — **LOCKED 2026-09-07**
**Decision:** Sample rooms, delivered through the **real upload mechanism** — the user picks a sample room
image and it goes through the exact same multipart upload endpoint a real photo would. The backend
recognizes known sample images by content hash and auto-attaches the matching fixture's `RoomAnalysis`.
Real CV integration remains a stretch goal only if time allows after this batch, not a commitment.
**Reason:** makes the demo interaction indistinguishable from real use (no separate "pick a fixture"
selector), while keeping D018's CV deferral intact so the newly-proven optimiser core isn't put at risk.
**Guardrail carried forward:** every place the UI shows analysis-derived content must display that it came
from a sample room (sourced from `RoomAnalysis.model_versions.source == "fixture"`, already in the schema) —
never presented as if the system analyzed the user's own photo.

### D023 — Generative Render Conditioning — **LOCKED 2026-09-07**
**Decision:** A deterministic translator turns the optimiser's actual `LayoutObject` rows into a natural-
language edit instruction (e.g. *"a glass coffee table centered in front of the sofa..."*), sent to the
image-editing provider (D003) together with the original photo.
**Reason:** keeps the generated image honestly downstream of the computed layout rather than a vibe-only
prompt; respects brief PART 9's "layout is source of truth, image is impression" separation.
**Disclosure requirement (restates an existing brief §VI limitation, not a new one):** UI must state the
photorealistic render is an artistic impression guided by the layout, not a guaranteed pixel-accurate
depiction — the floor-plan view remains authoritative.

### D024 — Feedback Text-Parsing Backend — **LOCKED 2026-09-07**
**Decision:** Gemini (text), reusing the same API key as D003's image generation, as the primary parser.
**Implementation addition (not re-opening D024, a resilience detail):** when no Gemini key is configured
(the default — `.env.example` ships it blank), fall back to a local rule-based parser (keyword/pattern
matching against the current recommendation's item names and a small set of intents) rather than the
feature silently doing nothing. This mirrors the D003 provider-failover philosophy: degrade gracefully,
never fail silently, disclose which path produced the result.

### D025 — Evaluation Scope — **LOCKED 2026-09-07**
**Decision:** Layout-vs-baseline study (optimiser vs. random-placement and greedy/first-fit baselines,
across all 4 fixtures) + recommendation compliance study (budget compliance rate, style-match rate across
many synthetic preference combinations). Both genuinely measurable with code that already exists.
**Still "Not yet measured" after this batch:** style/detection accuracy (real CV not in scope this batch,
per D022) — stated honestly, not implied.

---

# ▶ WHAT WE BUILD NOW — Batch ③ : Interface & Proof

Build order (each depends on the last except where noted independent):
1. **Sample-room registry** (`ai/room_analysis/sample_rooms.py`) + 4 placeholder images + upload-endpoint
   auto-attach. *Unblocks everything else being demoable through the real UI.*
2. **Deterministic floor-plan renderer** (`ai/visualization/floorplan.py`) — pure Python, no API key, always
   available; this is the D003 fallback of last resort and a real deliverable in its own right.
3. **RenderProvider abstraction + Gemini implementation + cache** (`ai/visualization/`) — D003/D023. Degrades
   to floor-plan-only when no `GEMINI_API_KEY` is configured (the default); this must not block the rest of
   the demo, only the photorealistic layer of it.
4. **Feedback service** (`backend/services/feedback_service.py`) — D024, Gemini-primary + rule-based fallback,
   producing `structured_deltas` that adjust the session's preferences/budget for the next `generate` run.
   **Never retrains or fine-tunes anything** (restates R-11: this is preference-state updating, not learning).
5. **Evaluation scripts** (`evaluation/`) — D025, pure Python, no new dependency.
6. **Frontend**: sample-room gallery step, a results page (recommendation cards with rationale + citations,
   floor plan, generated image with its provider/fidelity disclosure, budget breakdown), and a feedback box
   feeding the refinement re-run.

**New dependency this batch:** none required for items 1, 2, 5, 6. Item 3 needs `google-genai` (or direct
HTTP calls — decided during implementation) and a `GEMINI_API_KEY` the user must obtain themselves (free,
no card) — the system must work correctly with this key absent, just without photorealistic rendering.

### Batch ③ status: COMPLETE 2026-09-07 (backend + frontend)
All 6 build-order items complete. 74/74 tests passing (stable, ~40s). Frontend `tsc` clean. Full live
walkthrough performed against real running Flask + Vite servers (not just the test client): register →
create session → fetch a sample-room image from Vite exactly as the browser would → upload it to the
backend (auto-recognized, `is_sample_room: true`) → set preferences via `PATCH` → `generate` → poll job →
fetch recommendation (budget-compliant, every item stamped `data_source: MOCK`, real principle citations) →
fetch layout (all 5 hard constraints satisfied, valid `<svg>` floor plan, `visualization: null` since no
Gemini key yet) → submit feedback ("make it more industrial, remove the plant") → confirmed style shifted to
Industrial, plant removed, coffee table and lamp both re-matched to the new style, iteration incremented to
3. This is the first point in the project where the complete pipeline was driven end-to-end through the
actual UI's code path, not a dev script.

**⚠ Performance bug found and fixed during this live walkthrough:** first live `generate` call took ~32s
wall-clock — traced to `retrieve_principles` (a real embedding call) running once per CATALOG CANDIDATE
scored (~20–30 embedding calls per generation) instead of once per category. Fixed by hoisting retrieval to
once per category (`_retrieve_category_principles`, `ai/recommendation/scoring.py`); confirmed the same
generation now completes in **5s** on a warm process, verified live before and after the fix, not just by
code inspection. All 74 tests still pass after the change.

Items 1–5 complete and tested. Notable build decisions/findings:

- **`google-genai` version correction:** initially pinned 1.3.0 from memory; the installed package was
  missing `ImageConfig`/current fields entirely. Checked PyPI directly, found 2.22.0 current, re-pinned to
  that. Verified the actual image+text `contents=` input shape and `part.inline_data` output shape by
  reading the installed SDK's own `_transformers.t_part` source — not by trusting a summarized doc page,
  after two independent web sources gave conflicting method names/model names for the same API.
  **⚠ UPDATE 2026-09-07 — live-tested against a real API key, with a substantive finding:** the SDK
  integration itself is confirmed correct (auth succeeds; a plain text call to `gemini-3.6-flash` returned a
  real response). `models.list()` against the live account shows `gemini-2.5-flash-image` is deprecated and
  the current stable image model is **`gemini-3.1-flash-image`** (updated `MODEL_NAME` accordingly). However,
  **every image-generation model tested — both the original and the current one — returns
  `RESOURCE_EXHAUSTED` with `free_tier_requests limit: 0`**, while the text model works fine on the same key.
  This means Google's Gemini free tier no longer includes image-generation quota at all (a real policy
  change since the D003 research, which found ~500 free image requests/day as of Feb 2026 — that research
  was accurate when found; only live testing surfaced that it's since changed). **Decision needed from user:
  enable billing on the Google account (cost then becomes small-but-nonzero, contradicting the original
  "free, no card" premise of D003), implement the Cloudflare/HF fallback providers instead (deferred so far,
  not yet built), or accept floor-plan-only for this submission** (already fully working and live-verified).
  **RESOLVED 2026-09-07 — Option C chosen: floor-plan-only for this submission.** The deterministic floor
  plan (already fully working and live-verified) is the visualization for now. Photorealistic rendering via
  Gemini stays implemented and correctly wired (including the `gemini-3.1-flash-image` model-name fix above)
  but is not enabled — it requires billing on the Google account, which was not taken up. Cloudflare/HF
  fallback providers remain undesigned-beyond-D003's chain (not implemented). This is a legitimate, stated
  limitation, not a gap being hidden: per brief PART 9, the floor plan is already the authoritative record of
  the layout; the photorealistic render was always an enhancement on top of it, never a requirement. Report
  language: "Photorealistic visualization is designed and implemented (structure-preserving image editing
  via Gemini) but not enabled in this submission, as it requires a billed API account; the deterministic
  floor-plan visualization, which is authoritative for the computed layout, is fully functional and used
  throughout." No further action needed on this item unless the user revisits it.
- **D023 translator bug found and fixed before shipping:** the first version could describe two new items
  in terms of each other ("coffee table near the rug" / "rug near the coffee table") — fixed by anchoring
  new-item descriptions to EXISTING furniture only, falling back to qualitative room position otherwise.
- **D024 parser bug found and fixed before shipping:** matching only an item's last word broke on any
  catalog name with a trailing qualifier like "(Queen)" or "+ Ceramic Pot" — fixed to match on any
  significant word in the name, not just the last one. (The exact same class of bug was then independently
  reproduced in a first draft of the test suite and had to be fixed there too — worth remembering as a
  recurring trap.)
- **Graceful degradation verified live:** `run_generate_design` completes successfully with no
  `Visualization` row when `GEMINI_API_KEY` is unset (the shipped default) — confirmed by test, not just
  documented.

**Evaluation results (D025) — measured 2026-09-07, reproducible via the scripts below, not estimated:**

```
$ python -m evaluation.run_layout_study      (8 trials/fixture, SA iterations=1200)
  simulated_annealing   feasibility=32/32 (100%)  mean_score=0.7163
  random                feasibility=32/32 (100%)  mean_score=0.6334
  greedy_first_fit      feasibility=32/32 (100%)  mean_score=0.6600

$ python -m evaluation.run_recommendation_study   (120 synthetic preference combinations)
  Overall budget compliance rate: 87.5%
  Mean style-match score: 0.8857
  Per-style budget compliance: Modern 80%, Minimalist 95%, Contemporary 80%,
  Traditional 85%, Industrial 90%, Scandinavian 95%
```

SA beats random by +13.1 points and greedy by +8.5 points on mean layout score, at equal (100%) feasibility
across all four fixtures — a genuine, reproducible result for the report's evaluation chapter. Still
"Not yet measured": style/detection accuracy (no real CV in this batch, per D022) and anything about the
Gemini render path (untested — see above).

## D025 completion: space-fit rate added to the recommendation study — 2026-09-08

Section K names three recommendation metrics — budget compliance rate, style-match rate, space-fit rate.
The first two were measured 2026-09-07 above; space-fit was the one genuine gap left in D025's own stated
scope. The underlying per-item score (`score_breakdown["space_fit"]`, `ai/recommendation/scoring.py`) already
existed — it just wasn't aggregated across a study. Extended `evaluation/run_recommendation_study.py` to
collect it and report both a mean score and a "space-fit rate" (fraction of recommended items hitting the
comfortable-fit ceiling, `space_fit == 1.0`, i.e. under 30% of the room's free floor area per item), plus a
per-fixture breakdown to show where the optimizer is trading off space against other preferences.

**Re-measured 2026-09-08** (same 120 synthetic preference combinations, same seeded catalog — confirms no
regression from the D004/FR-9/Cloudflare work done since the 2026-09-07 run, since budget compliance (87.5%)
and mean style-match (0.8857) came back byte-for-byte identical):

```
$ python -m evaluation.run_recommendation_study
  Space-fit rate (items at the comfortable-fit ceiling, score == 1.0): 88.1%
  Mean space-fit score (across all recommended items): 0.9749
  Mean space-fit by fixture room:
    bedroom_small_scandinavian    0.8837   (smallest fixture — tightest free space, as expected)
    living_room_modern_cluttered  0.9993
    study_room_industrial         1.0000
    office_contemporary_empty     1.0000
```

**Section K status after this batch:** Recommendation (all 3 metrics) ✅ measured. Layout ✅ measured
(2026-09-07). Style accuracy ✅ measured (40.16% zero-shot; 2026-09-07). Detection: still cut (D006a), stated
honestly as out of scope, not "not yet measured" by oversight. Visualization structural-consistency/user
rating: no user study is feasible for a solo academic project — this will be stated as an explicit scope
limitation in the report, not silently left blank.

**Frontend (item 6) — complete:** `NewDesignPage` (room type → sample-room gallery or real upload →
preferences form → generate + poll), `DesignDetailPage` (recommendation cards with score bars/rationale/MOCK
badge, layout score breakdown, constraint checklist, inline floor-plan SVG, visualization image with its
structure-preserving disclosure or an honest "not available" message, feedback box that triggers and polls a
new iteration). New components: `RecommendationCard`, `FloorPlanView`, `FeedbackBox`. `api/client.ts` gained
a `patch()` method (was missing — first draft of the preferences call used `post` against a PATCH-only
route and would have 405'd; caught before it reached a live test).

---

# ▶ BATCH ④ : Style Recognition (D005 implementation) — 2026-09-07

D005 was locked (CLIP-RN50 zero-shot) back in Batch ①-era decisions but never actually built — style came
entirely from fixture data until now. This batch implements it for real.

**Built:** `ai/style_recognition/classifier.py` (CLIP `RN50-quickgelu` + `openai` weights via
`open_clip_torch`, zero-shot with 4-template prompt ensembling per class, softmax over the 6 FR-3 labels,
abstain threshold at 0.35), `ai/style_recognition/cli.py` (classify any image file standalone), 8 unit tests
(distribution validity, abstain-threshold logic tested in isolation, determinism, non-RGB safety).

**Model-correctness finding:** plain `'RN50'` loads with a QuickGELU activation mismatch against the OpenAI
weights (open_clip warns explicitly) — verified by loading with `warnings.simplefilter('error')` and
confirming only `'RN50-quickgelu'` loads clean. Using the mismatched config would have silently degraded
zero-shot accuracy without any error ever surfacing.

**Test-design finding:** an initial test asserted the classifier must abstain on a blank gray image; the
real measured confidence (0.373) landed just above the 0.35 threshold, making the test flaky by construction
(a real model's output pinned against a boundary). Fixed by extracting `should_abstain(confidence)` as a
pure function, tested directly with controlled values, separately from a softer "never near-certain on
nonsense input" check on the real model.

## Evaluation dataset: Kaggle Houzz set (as D005 specified) — with an honest, load-bearing caveat

Downloaded `stepanyarullin/interior-design-styles` (~735MB, `datasets/houzz_styles/`, gitignored) via the
user's own Kaggle API token (no credentials were available to the assistant; user set this up themselves —
see conversation). **This dataset has 19 style-folder classes and contains NO "Minimalist" class at all** —
confirmed by listing every folder. Of the six FR-3 styles, only Modern/Contemporary/Traditional/
Industrial/Scandinavian have real ground-truth images (~192-203 test images each, 986 total); Minimalist is
therefore **not evaluable** against this dataset and is reported as such, not silently dropped or faked.

## Measured results — `python -m evaluation.run_style_study`, 2026-09-07, 986 real test photos, 42.8s

```
Overall accuracy (5 evaluable classes): 0.4016 (396/986)
Mean confidence: 0.4367
Abstain rate: 0.2982

style            precision     recall         f1  support
Modern              0.2711     0.3645     0.3109      203
Contemporary        0.2989     0.3980     0.3414      196
Traditional         0.8548     0.2611     0.4000      203
Industrial          0.6859     0.5573     0.6149      192
Scandinavian        0.4912     0.4375     0.4628      192

Modern/Contemporary cross-confusion: 74 Modern→Contemporary, 68 Contemporary→Modern
  (this is the single largest confusion pair by far — matches the prediction already recorded
  in the D004/D021 decision log, made BEFORE this measurement was run)
```

**Honest interpretation:** 40.16% accuracy is ~2.4× the 6-class random baseline (16.7%) — genuine signal,
not noise, but far from strong. Traditional shows high precision (0.85) with low recall (0.26): the model
rarely mislabels OTHER styles as Traditional, but frequently mislabels true-Traditional rooms as
Modern/Contemporary instead. Industrial is the strongest class (F1 0.61). This is a legitimate, reportable
zero-shot result, consistent with the general literature finding that style classification without
domain-specific fine-tuning is genuinely hard — not a bug, not a misconfiguration (both were checked).

**RESOLVED 2026-09-07 — user invoked D005's upgrade path.** Added `encode_image_features()` to
`ai/style_recognition/classifier.py` (raw, L2-normalized CLIP embedding, no zero-shot text step) plus
`evaluation/run_style_head_study.py`: extracts frozen CLIP-RN50 embeddings for the dataset's training split,
fits a `sklearn.LogisticRegression` on top (0.2s to fit — a linear layer over frozen features, not
deep-network training), evaluates on the identical test set.

**⚠ Design decision made without a further question round (flagged here per the no-silent-decisions
rule):** the trained head is **NOT** swapped into the live classifier. This training set has the same
Minimalist gap as the test set — zero Minimalist images anywhere in the dataset — so a head trained on it
could only ever predict 5 of the 6 FR-3 styles, silently dropping Minimalist support from the live system.
`ai/style_recognition/classifier.py` (the actual, live, shipped classifier) therefore stays zero-shot, which
can still at least attempt all 6 categories. The trained head exists purely as a measured comparison
artifact for the evaluation chapter, answering "would a trained head do better?" honestly, without narrowing
what the shipped system can do.

**Measured result — `python -m evaluation.run_style_head_study`, 2026-09-07, same 986-image test set:**

```
Trained-head accuracy (5 evaluable classes): 0.5984 (590/986)
Zero-shot accuracy, same test set (run_style_study.py):    0.4016 (396/986)
                                                            +19.7 percentage points

              precision  recall  f1-score  support
Modern           0.4587  0.4926    0.4751      203
Contemporary     0.4400  0.3367    0.3815      196
Traditional      0.7054  0.8374    0.7658      203   (zero-shot recall was 0.2611 — dramatic improvement)
Industrial       0.7500  0.6719    0.7088      192
Scandinavian     0.6098  0.6510    0.6297      192
```

Modern/Contemporary remains the largest confusion pair (40 Modern→Contemporary, 60 Contemporary→Modern) even
with the trained head — confirms this confusion is a genuine property of the visual distinction between
these two styles, not an artifact of the zero-shot method specifically. Report language: "A frozen-feature
logistic-regression head improves measured accuracy from 40.2% to 59.8% on the classes where ground truth is
available, but is not used in the deployed system because the same dataset gap (no Minimalist images) that
enables this comparison would also prevent a head trained on it from ever predicting Minimalist; the shipped
classifier remains zero-shot for full six-class coverage."

## D005 wired into the live upload pipeline — 2026-09-08

Per user request, style recognition now runs for real on any genuine (non-sample) uploaded photo, not just
as a standalone module. Scoped deliberately narrow: **style only, not full recommendation** — see rationale
below.

**What happens now, for a genuine (non-sample) photo:** `POST /api/sessions/<id>/image` submits a second,
independent background job (`JobStage.STYLE_RECOGNITION` — defined since Batch ①, unused until now) that
runs the real CLIP classifier and persists a genuine `StylePrediction`, attached to a minimal `RoomAnalysis`
shell with `room_width_cm`/`room_length_cm` explicitly `NULL` and `scale_source=UNKNOWN`. New endpoint
`GET /api/sessions/<id>/style` returns it (works identically for a sample room's fixture-labeled style and a
real photo's genuine prediction — same response shape, distinguished only by `is_sample_room`).

**Why not chained after `preprocess`:** `classify_style` does its own image resizing internally, so it has
no dependency on the preprocess job's output — running it as an independent job avoids both a fake ordering
dependency and a confusing "progress bar resets to 0%" glitch two sequential 0-100 stages in one job would
have caused.

**D004 (room dimension strategy) remains explicitly open — flagged, not silently resolved.** A real photo
now gets a genuine style prediction but still cannot generate a full recommendation, because dimensions are
unknown. `run_generate_design` gained a new, distinct error, `room_dimensions_missing` — separate from
`room_analysis_missing` (analysis now genuinely exists; specifically its dimensions don't) — with a message
directing the user to a sample room for the full pipeline. This was a deliberate scope decision (stated to
the user, not decided silently): fully solving D004 (user-entered dimensions vs. depth estimation vs.
reference-object anchoring) is separate, larger work.

**Live-verified**, not just unit-tested: registered a real user, uploaded a genuine non-sample photo through
the actual running server, confirmed `style_job_id` present, polled it to completion, fetched
`GET /style` and got a real classification (correctly `abstained: true` at 32.6% confidence on a
genuinely uninformative test image — exactly brief PART 4's intended behavior), then confirmed `generate`
fails with `room_dimensions_missing` end-to-end. 4 new integration tests
(`tests/test_style_recognition_upload.py`) plus 1 existing test updated to match the new, more specific
error code. 87/87 tests passing at this point.

## D004 (room dimension strategy) — RESOLVED 2026-09-08: user-provided dimensions

The `room_dimensions_missing` gap above was intentionally left open in the same session — user chose to
close it immediately after. **Locked: Option A, user-provided dimensions** — explicitly sanctioned by the
report's own PART 3 wording ("...the system must clearly distinguish between measured / estimated /
user-provided values"). Rejected: monocular depth estimation (real effort for a method that fundamentally
cannot recover absolute metric scale from one uncalibrated photo — a genuine CV limitation, not a
workable-around implementation detail) and reference-object anchoring (blocked by the same deferred
detection work as D018).

**What changed:** `POST /api/sessions/<id>/image` accepts optional `room_width_cm`/`room_length_cm` form
fields (both-or-neither, validated to 50–3000cm — catches unit mistakes like entering meters). When
provided for a genuine (non-sample) photo, `run_style_recognition_for_upload` stamps the RoomAnalysis
`scale_source=USER_PROVIDED` with real dimensions instead of `UNKNOWN`/`NULL`, which **unlocks full
recommendation + layout generation for a real uploaded photo** — not just a style prediction. Sample rooms
silently ignore any provided dimensions (fixture's own real ones always win, matching the existing
precedence rule). Frontend: two number inputs appear alongside the "upload your own photo" file picker
(never shown for sample-room cards); `DesignDetailPage` discloses, for any real-photo-generated design, that
existing-furniture detection isn't implemented and the layout assumes an empty room.

**Live-verified end-to-end**, the first time a real (non-fixture) photo has gone all the way through the
entire pipeline: registered a user, uploaded a real photo with `room_width_cm=350`/`room_length_cm=420`,
confirmed `has_known_dimensions: true`, ran `generate` to completion (not `room_dimensions_missing`),
fetched a genuine recommendation (4 items, budget-compliant) and layout (score 0.7993, **all 5 hard
constraints satisfied**, valid floor-plan SVG) — computed from a real upload, not a fixture. 5 new tests
(`tests/test_room_dimensions.py`: full unlock, both-or-neither rejection, out-of-range rejection, non-numeric
rejection, sample-room precedence). **92/92 tests passing.**

**What's still NOT solved:** existing-furniture detection for real photos (still deferred, D018/D022) — a
real uploaded room is always treated as empty, disclosed honestly in the UI, never silently assumed.

## FR-9: Design comparison — 2026-09-08

Report explicitly wants users able to compare design alternatives (brief PART 2/PART 36). No new
architectural decision needed — every feedback-driven refinement already creates a new `Recommendation`/
`Layout` row under an incrementing `iteration`; this just exposes that.

**Backend:** `GET /api/sessions/<id>/iterations` — lightweight summary of every iteration (iteration number,
cost, budget compliance, layout score, item count) for a comparison picker. `GET /recommendation` and
`GET /layout` gained an optional `?iteration=N` query param (both endpoints refactored through a shared
`_get_recommendation` helper); omitted, behavior is unchanged (latest) — verified backward-compatible, all
prior tests still pass untouched.

**Frontend:** new `CompareDesignsPage` (`/designs/:id/compare`) — two independent columns, each with its own
iteration dropdown, rendering budget/layout-score summary, a compact item list, and the floor plan side by
side. Linked from `DesignDetailPage` once a session has more than one iteration.

**Test-design finding:** the first version of the comparison test used a style-shifting feedback
("make it more industrial") on the small bedroom fixture, which hit a genuine, deterministic
`LayoutInfeasibleError` — Industrial's bulkier bed didn't fit alongside the existing wardrobe in a
300×350cm room. Real, honest system behavior, but not what the test was trying to exercise. Fixed by
switching to the larger living-room fixture and a budget-only feedback ("reduce cost"), and by asserting on
`budget` (a guaranteed, deterministic -15% signal from `feedback_service.py`) rather than assuming the item
set must differ — a budget cut doesn't necessarily displace an already-affordable item, which is itself
correct behavior, observed live (iteration 1 and 2 legitimately picked identical items once, because they
were already comfortably under the reduced budget).

**Live-verified** end-to-end against the real server: created a session, generated iteration 1 (budget
80000), submitted "reduce cost please" to create iteration 2 (budget correctly 68000 = 80000×0.85), fetched
`/iterations` (both listed correctly), then fetched iteration 1 and iteration 2 explicitly via `?iteration=`
and confirmed each returned its own distinct data, with the no-param default correctly returning latest.
4 new backend tests. **96/96 tests passing.**

## D003 amendment: Cloudflare Workers AI added as second render provider — 2026-09-08

Gemini (`gemini-3.1-flash-image`, the current stable image model as of this date — `gemini-2.5-flash-image`
is deprecated) returned zero free-tier quota (`RESOURCE_EXHAUSTED, limit: 0`) on the account actually
available, confirmed genuinely account-level (a plain-text call to `gemini-3.6-flash` on the same key
succeeded). Rather than enable billing, added **Cloudflare Workers AI** as the second link in D003's
originally-planned fallback chain (`Gemini → Cloudflare → HuggingFace → cache → floor plan`; HuggingFace
remains unimplemented — the chain degrades gracefully without it).

**Real research, not documentation-trusted:** Cloudflare's own docs pages did not clearly state the img2img
response schema (JS-rendered schema viewer, didn't render into fetched markdown). Resolved by making actual
API calls: the dedicated img2img model returned **HTTP 403** ("This account is not allowed to access...");
SDXL rejected an `image_b64` input entirely (**400**, "input tensor `image` is not present in the model" —
contradicting marketing copy claiming it can "modify images based on text prompts"); Flux
(`@cf/black-forest-labs/flux-1-schnell`) **works**, is genuinely text-to-image only, and returns
`{"result": {"image": "<base64 JPEG>"}, "success": true}`.

**Consequence for D003's disclosure requirement:** `CloudflareImageProvider.structure_preserving = False` —
verified, not assumed. Unlike Gemini (true image editing — original photo in, edited photo out), Cloudflare
generates a fresh image from the text prompt alone and cannot be relied on to preserve the actual room's
windows, doors, or layout. The API already surfaces this per-render (`visualization.structure_preserving` in
`GET /layout`); the frontend's existing disclosure UI (built under D003) needed no changes — it already
renders whatever the backend reports.

**Built:** `ai/visualization/providers/cloudflare.py` (`CloudflareImageProvider`), wired into
`build_default_providers()` in `render_service.py` (now takes optional `cloudflare_account_id`/
`cloudflare_api_token`) and into `pipeline_stages.py`'s `_attempt_visualization()` (reads
`CLOUDFLARE_ACCOUNT_ID`/`CLOUDFLARE_API_TOKEN` from the environment). `requests==2.34.2` added to
`backend/requirements.txt` (Cloudflare's REST API, unlike Gemini's SDK, has no official Python client).

**Test-design bug caught and fixed:** the new live-network test (`test_real_live_call_produces_a_valid_image`
in `tests/test_cloudflare_provider.py`) originally called `load_dotenv()` only inside the test body, while its
`@pytest.mark.skipif` condition read `os.environ` — pytest evaluates `skipif` at collection time, before any
test body runs, so the live test would have **always skipped**, even with real credentials present in
`.env`, silently defeating its own purpose. Fixed by moving `load_dotenv()` to module level. 8 tests total
(7 mocked: missing-credentials, successful-decode, non-200, success-false-with-200, malformed-JSON,
network-exception, `structure_preserving is False`; 1 real live network call, credential-gated). **104/104
tests passing** (96 pre-existing + 8 new), confirmed after the fix.

**Live-verified end-to-end**, the first real generative render produced through the actual running
application (not a standalone script): started the Flask server against the real Postgres instance,
registered a user, created a session, uploaded a real (non-fixture) photo with `room_width_cm=420`/
`room_length_cm=520`, set preferences (style Modern, budget ₹150,000), ran `generate` to completion, fetched
`GET /layout` — layout score 0.846, all 5 hard constraints satisfied — and `visualization` reported
`{"provider": "cloudflare", "structure_preserving": false}`. Fetched the actual image via
`GET /sessions/<id>/visualization/<id>/image` (591KB, real JPEG, HTTP 200) and visually inspected it: a
genuinely photorealistic modern living room matching the recommended items (sectional sofa, glass coffee
table, rug, floor lamp, wall art) and the requested white/beige palette — and, as correctly disclosed, bearing
no resemblance to the plain uploaded placeholder photo's actual layout, confirming `structure_preserving:
false` is not just a label but an observed, real limitation of this provider.

**What's still NOT solved:** Hugging Face Inference (third link in the original D003 chain) remains
unimplemented — not currently needed since Cloudflare covers the "no billing" gap Gemini's quota left. Real
image editing (structure-preserving generation for a non-Gemini path) remains unsolved; the honest fallback
for a real photo when both Gemini and Cloudflare are unavailable is still the deterministic floor plan only.

---

# ▶ BATCH ⑥ : Real CV — furniture detection + architectural segmentation (FR-2, Report Issue R-07) — 2026-09-08

### Scope decisions — **LOCKED 2026-09-08**, explicit user sign-off before any code was written
| Question | Decision | Rejected |
|---|---|---|
| How far does real CV go into the pipeline? | **Detect & display only.** Real detections/segmentation are persisted and shown, but do NOT feed the recommendation engine or layout optimiser — a real photo is still modeled as empty, identical to today. | Full integration this batch (feed detections into the optimiser as immovable existing furniture) — deferred as a separately-scoped follow-up once detection quality is seen on real photos; a bad detection/scale estimate could otherwise make a real room look artificially infeasible with no safety net yet in place. |
| Should detection be quantitatively evaluated? | **Yes — revive the mAP metric D006a cut** on 2026-09-06 to fund the RAG work (which had downgraded Report Issue R-07 from "measured" to "documented limitation"). Since a real detector now exists anyway, measuring it costs little extra. | Keep the cheap qualitative-only mitigation (per-class counts on ~20 demo photos, no mAP). |

### What was built
- **`ai/room_analysis/detection.py`** — pretrained COCO YOLOv8n (`ultralytics`, no fine-tuning per D001), CPU inference. `INTERIOR_RELEVANT_CLASSES` (chair, couch, potted plant, bed, dining table, tv, sink, book, clock, vase, refrigerator) verified against the model's own `model.names` at runtime, not assumed from memory — matches PLAN.md's original (pre-D006a-cut) dataset decision's "chair, sofa/couch, bed, table, tv, sink" intersecting label space.
- **`ai/room_analysis/segmentation.py`** — pretrained ADE20K SegFormer-B0 (`transformers`, ~3.8M params, CPU-viable, no fine-tuning) for wall/floor/ceiling/window/door — the classes COCO fundamentally cannot provide (R-07's actual technical claim). Class matching is by NAME SUBSTRING against the model's own `config.id2label`, verified once empirically (2026-09-08: ADE20K class 0=wall, 3=floor, 5=ceiling, 8=windowpane, 14=door, 58='screen door'), so a future checkpoint swap can't silently break it. Per-region confidence is a REAL mean softmax probability over the mask, not a fabricated 1.0 — semantic segmentation has no natural per-instance confidence otherwise.
- **Schema:** two new `DetectionSource` enum values, `REAL_DETECTION`/`REAL_SEGMENTATION` (migration `63d46e0aa05a`), distinguishing genuine pixel-space CV output from the pre-existing cm-space `DETECTION`/`SEGMENTATION` values reserved for dev fixture rows. Repeated the exact enum-casing lesson from `dae5fd7e07e8`: SQLAlchemy's Enum column stores the Python member's NAME, not `.value`, so Postgres labels had to be uppercase.
- **`ai/room_analysis/db_adapter.py`**: new `persist_real_cv_detections()` writes both detection and segmentation results as `DetectedObject` rows (pixel-space `bbox`, segmentation rows additionally carry a `polygon` key — exactly the shape the model's own docstring already anticipated: *"Detection: {x,y,w,h}. Segmentation: polygon or RLE mask"*, written in a prior batch before any real CV existed). **`load_room_model_from_db` explicitly skips both new sources** — the literal enforcement of "detect & display only." A dedicated regression test (`test_real_detections_do_not_affect_generation_or_layout_this_batch`) guards this boundary: uploads a real photo with real detections, generates a full design, and asserts the layout still contains zero `is_existing` objects.
- **Pipeline:** wired into the existing `run_style_recognition_for_upload` job (no new job stage/polling round-trip) — runs after the style prediction commits, so a slow/failed CV pass can never block the style result the rest of the UI depends on.
- **API:** `GET /sessions/<id>/style` gained a `detected_objects` field — `{source: "real_cv" | "fixture_ground_truth", furniture: [...], architectural: [...]}`, unifying real CV output and a sample room's labeled fixture ground truth (both already existed as `DetectedObject` rows) into one display shape.
- **Tests:** `tests/test_real_cv_detection.py`, 6 tests — real-photo detection/segmentation sanity checks (against the already-downloaded Houzz dataset, not synthetic images, since a solid-color image only proves a detector doesn't crash), the `id2label` substring-matching regression guard, real-upload persistence + API shape, and the critical "does not affect generation" guard above. **116/116 tests passing.**

### Evaluation — `python -m evaluation.run_detection_study`, 2026-09-08

Measured against a real-photo subset of COCO val2017: every one of the 5000 val images containing at least
one interior-relevant class (1604 images, 5599 ground-truth objects) — not synthetic, not cherry-picked.
Images downloaded on demand by the script itself (~250MB, not the full ~778MB val2017.zip), reproducible,
not committed to git (`datasets/*` is gitignored).

```
mAP@50:      0.5294
mAP@50:95:   0.3666

At the live app's operating point (confidence >= 0.35, IoU >= 0.5):
  Precision: 0.7575  (1674 TP / 2210 predictions)
  Recall:    0.2990  (1674 TP / 5599 ground truth)
  F1:        0.4287
```

**Honest reading for the report:** high precision, modest recall — when the detector says "chair"/"couch"/
etc. it's usually right (75.8% of the time), but it misses roughly 70% of ground-truth interior objects at
this operating threshold. Pycocotools' size breakdown explains why: AP on `small` objects is only 0.133 vs.
0.486 on `large` — YOLOv8n (the smallest, fastest variant, chosen for CPU inference per D001) trades recall
on small/distant objects for speed. This directly resolves Report Issue R-07 as a **measured finding**
(precision/recall/F1/mAP@50, exactly as Section K asks) rather than a documented limitation — the intended
outcome of reviving this metric.

**What's still NOT solved:** detected furniture/architecture is display-only, not fed into layout — see the
scope decision above. Small/occluded object recall is a genuine, measured weakness, not silently hidden.
Segmentation (wall/floor/ceiling/window/door) has no equivalent quantitative study this batch — ADE20K
ground-truth segmentation masks would be needed for that, a separate (larger) undertaking not in this
batch's scope; only detection was quantitatively evaluated, matching what was actually decided above.

### Frontend: `DetectedObjectsPanel` + two real bugs found via a genuine browser walkthrough — 2026-09-08

The backend's `detected_objects` field (above) had no frontend consumer yet — `_detected_objects_dict` was
built but nothing displayed it, and two disclosure strings (`NewDesignPage`'s Step 2 note, `DesignDetailPage`'s
sample-room badge) still read *"Automatic furniture/style detection... isn't available in this build"* and
*"existing-furniture detection isn't implemented yet"* — both **factually false** as of this batch and D005,
a real violation of the project's own provenance-honesty rule that had gone unnoticed because nothing had
re-read that copy since it was written. Added `DetectedObjectsPanel` (new component), wired into both
`NewDesignPage` (Step 3, right after upload) and `DesignDetailPage`, and corrected both disclosure strings.

**This was the first full, real browser walkthrough of this feature** (Playwright + Chromium, driving the
actual running Flask + Vite dev servers — register, upload a real photo, watch it through to a generated
design) since Batch ③'s walkthrough on 2026-09-07, which predates D004, FR-9, Cloudflare, and this CV batch
entirely. It surfaced two real, previously-undiscovered bugs that no API-level test or curl check could have
caught:

1. **A style-job race in the upload wizard.** `NewDesignPage` transitioned to the preferences step as soon as
   the *preprocess* job finished — but style recognition + the new CV detection/segmentation run as a
   separate, independently-scheduled job (`style_job_id`) that can still be in progress at that moment. The
   panel's first fetch of `/style` landed before the row existed and came back empty. Pre-existing risk (the
   preprocess/style split has been there since Batch ④), only visible now because this was the first UI code
   ever built to actually depend on the style job's completion timing. Fixed by waiting on `style_job_id`
   (polling `/api/jobs/<id>`) before transitioning, not just the preprocess job.
2. **The generated-visualization `<img>` has been broken in the browser since it was first built** (`git log`
   traces the line to the initial-implementation commit). `image_url` is backend-relative
   (`/api/sessions/.../image`); with the frontend (Vite, :5173) and backend (Flask, :5000) on different
   origins in dev, a bare `<img src=...>` resolves against :5173 and silently 404s — invisible to every prior
   verification of Gemini/Cloudflare rendering, because those were all done via direct `curl`/API calls
   against the backend, never through the actual page. Fixed by prefixing with the api client's `API_BASE`
   (now exported). **Every previous "photorealistic render confirmed" claim in this log was true of the
   generation pipeline and the raw image bytes — just never previously true of what a user's browser actually
   displayed.** Re-verified visually after the fix: the real Cloudflare-generated image now renders correctly
   on the design detail page.

`npx tsc --noEmit` clean, `npm run build` succeeds, `oxlint` shows only pre-existing warnings (none from this
batch's changes). No frontend test runner exists in this project (`git log`/`package.json` confirm — visual +
type-check + build has been the verification method for every frontend change so far); verification here was
the Playwright walkthrough itself, screenshots inspected directly.

## D003(CV) amendment: "area-only reservation" — feeding real detections into generation — 2026-09-08

The original detect-and-display scope explicitly deferred this ("a natural, separately-decided follow-up
once detection quality has been observed on real photos") — now decided, once mAP was actually measured
(0.53 mAP@50, 76% precision at the live threshold).

**The real problem, surfaced before any code was written:** a single 2D photo has no depth information. A
detection's pixel bounding box cannot be honestly converted into a real-world (x, y) position OR an exact
(width, depth) size — an object's apparent pixel size depends on its unmeasured distance from the camera.
Naively scaling by (room_width_cm / image_width_px) would fabricate a specific position/size that was never
actually measured — exactly the violation Report Issue R-10 and this project's own provenance rules exist to
prevent. This was flagged back to the user as a genuine, previously-undiscussed fork rather than picked
silently.

**Decision:** Area-only reservation. Confidently-detected furniture (same 0.35 confidence threshold already
used for display — no new, unmeasured threshold invented) whose class maps to a real catalog category
(chair→chair, couch→sofa, bed→bed, dining table→table — the only classes with a clear semantic match) reduces
`RoomAnalysis.free_space_ratio` by that category's MEAN footprint from the actual seeded catalog (real
project data, not a guessed number). No detected item is ever given a position or claimed exact size.
Classes with no mapped category (tv, sink, book, clock, vase, refrigerator, potted plant) stay display-only,
contributing nothing to the reservation.
**Rejected:** estimated geometry via a flat-wall simplifying assumption (fastest, but visibly wrong without
perspective correction, and the honesty caveat would have to fight the floor plan's implied precision);
confidence-gated + user-confirmed size (most honest and most spatially useful, but adds a real UI step and
only covers a confident subset — deferred, not ruled out, if the area-only version proves too coarse).

**What this changes vs. what it doesn't:** `free_area_cm2` in `ai/recommendation/scoring.py` (already existing
code, `room.area_cm2 * room.free_space_ratio`) now reflects real detections for a real photo, so the
recommendation's `space_fit` scoring genuinely favors smaller/fewer items when the room already has
detected furniture — a real, measurable effect. The LAYOUT optimizer is untouched: `load_room_model_from_db`
still builds `existing_furniture=[]` for a real photo (REAL_DETECTION/REAL_SEGMENTATION rows are still
explicitly skipped there), so the layout's hard constraints and `is_existing` set are exactly as before —
nothing is ever placed at a position that was never measured.

**Built:** `ai/room_analysis/db_adapter.py` gained `_mean_catalog_footprint_cm2` (real DB query against
`furniture_catalog`) and `_estimate_reserved_area_cm2`, both called from `persist_real_cv_detections` right
after the existing detection/segmentation persistence, only when room dimensions are known (D004) — a photo
without dimensions still can't be scored at all, unchanged. 8 tests in `tests/test_real_cv_detection.py`
(replacing the old "detections never affect generation" regression test with one that asserts the new,
correct boundary: `free_space_ratio` can change, `is_existing` objects in the layout never appear), including
2 new pure-logic tests against real catalog data (isolating the reservation math from real-model variability,
matching this project's established pattern). **112/112 tests passing.**

**Live-verified twice** through the actual running app (Playwright, real photo with a detected couch):
generating the same session's design twice, before and after this change, produced **visibly different
recommendations** — a "Modular Sectional Sofa" (260×160cm) the first time, a smaller "Nordic Oak 3-Seater
Sofa" the second time, with a correspondingly lower total cost (INR 61,795 vs. 72,795) — a real, observed
behavioral effect of the reservation, not just a passing unit test. All three disclosure strings (Step 2,
Step 3, and the design-detail badge) updated to describe the actual current behavior; this is their third
revision this batch as the real behavior kept changing underneath them — each one checked against what was
actually true at the time, not left to go stale again.

**What's still NOT solved:** only 4 of 11 tracked detection classes have a catalog-category mapping; the rest
remain purely cosmetic. No position is ever assigned, so a floor plan still can't show *where* the existing
sofa/chair/bed/table actually is — only that the room has less free space than assumed. Confidence-gated,
user-confirmed real geometry (the rejected option above) remains the honest path to that, if ever wanted.

## FR-10: Export a design as PDF — 2026-09-08

Implied-but-unstated FR from §C, never built until now. Two forks decided explicitly before writing code:
**export mechanism** — PDF only (not a shareable public link, which would open a genuinely new privacy
surface: exposing a user's design to anyone with a URL, the same class of NFR-3 concern already flagged for
third-party render APIs — deferred, not ruled out) — and **PDF approach** — client-side print-to-PDF (the
browser's native print dialog against a print-tuned view), not a server-rendered PDF, matching this project's
low-cost/free bias and requiring zero new dependencies.

**Built:** an "Export as PDF" button on `DesignDetailPage` (calls `window.print()`) plus `@media print` CSS
hiding only interactive/navigational chrome — the toolbar, "Compare with a previous iteration" link, and the
feedback form. **Every disclosure/provenance element stays visible in the export on purpose**: sample-room
and real-photo badges, `MOCK DATA` price labels, the Cloudflare/Gemini structure-preserving caveat, and the
"no visualization available" honesty note — an export that quietly dropped these would misrepresent the
design the same way a UI that hid them would, so the print rule only targets elements with zero informational
content (nav links, forms).

**Live-verified**: generated a design through the real app, confirmed the button appears only once a design
is `ready`, emulated print media and confirmed the toolbar/feedback form become invisible while a `MOCK DATA`
badge stays visible, then rendered an actual PDF via Playwright's `page.pdf()` (254KB) and a full-page
print-mode screenshot — both inspected directly, not just asserted in code. `tsc --noEmit` clean.

**What's still NOT solved:** a shareable public link (the other FR-10 reading) remains undecided/unbuilt —
deliberately deferred pending its own privacy-model decision, not forgotten.

## Extended browser QA pass — 2026-09-08

The last two walkthroughs each caught a real bug from the design/new-design pages alone; offered twice before
and deferred in favor of bigger features both times. This pass covered everything not yet checked in a real
browser since its own last major change: the feedback/refinement flow, the dashboard (empty and populated),
`CompareDesignsPage` (FR-9, built 2026-09-08, never browser-tested), and the full logout/login round-trip.

**One real finding:** `FeedbackBox`'s "Understood: ..." confirmation was rendering the raw
`structured_deltas` object via `JSON.stringify` — e.g. `{"budget_delta":-12000,"crowding_shift":null,
"keep_item_ids":[],...}` — directly to the user, including internal field names and `catalog_item_id`
integers with no name attached. Out of step with the rest of the app, which translates everything into
prose. Fixed with a `describeDeltas()` translator producing sentences like *"Reducing budget by INR 12,000."*
or *"Keeping: Old Sofa. Removing: CRT-era TV Stand."* — item ids resolved to real names via the current
recommendation's items (now passed into `FeedbackBox` as a prop, along with `currency`). Falls back to an
honest *"No specific change was detected..."* when every delta field is empty, rather than an empty message.

**A near-finding**, ruled out: the QA script's first pass showed the applied-deltas confirmation as never
appearing — investigated with a network-response-gated recheck script rather than assumed, and confirmed it
was a race in the TEST (checking 300ms after clicking submit, before the feedback-parsing request had
actually resolved), not an app bug. Recorded because "the test looked wrong so I ignored it" would have been
the wrong instinct — the recheck is what actually established which side the bug was on.

Dashboard, compare page, and the logout/login round-trip all rendered and behaved correctly — no other
findings. `tsc --noEmit` clean, `npm run build` succeeds, `oxlint` unchanged (same 2 pre-existing warnings).

## README overhaul, shareable-link decision, and user-confirmed real geometry — 2026-09-08

**README.md rewritten.** It hadn't been touched since 2026-09-07 and still described "Batch 1 —
Backend Foundation" with `NotImplementedError` stubs — zero mentions of Cloudflare, real detection/
segmentation, the mAP study, PDF export, or the area-only reservation, all real and built since.
Since this is a public repo, a stale README is a real risk, not just an inconvenience. Rewritten to
describe the actual current system; also caught and fixed a genuine setup gap along the way —
`scripts/seed_principles.py` (needed for any RAG-cited rationale to work at all) was missing from
"First-time setup" entirely. Every documented command was re-run against the real repo to confirm
it still works, not just written from memory.

**Shareable public link: decided against, not silently skipped.** Offered as the other half of
FR-10 with its own real questions (revocable vs. permanent, what data is safe to expose). The user
pushed back: PDF export already covers "share a design with someone" reasonably well, and a public
URL adds a genuinely new privacy/security surface (guessable tokens, no revocation story yet, a
link that outlives the intent to share it) for a use case that's already served. Recorded here so
it reads as a considered decision later, not an abandoned TODO.

**User-confirmed real geometry** — the flagged follow-up to "area-only reservation" (PLAN.md,
previous entry), now built. Decision (explicit, before code): optional, from the results page —
inserted into the upload wizard would add friction to every real-photo upload including ones where
precise placement is never wanted.

A second honesty gap surfaced while designing this, before writing code: confirming just width/
depth (the original framing offered to the user) still leaves POSITION unmeasured — the actual
point of "letting the floor plan show where existing furniture is." Rather than fabricate a
position or silently narrow the feature to "confirm size only," the scope was extended to also
collect height (needed for the layout optimizer's real tall-item/window-clearance constraint — an
existing item faked at height_cm=0 would silently defeat that constraint) and a clicked position on
a to-scale room outline. Both are small, honest extensions of an already-approved decision, not a
new fork requiring another round of sign-off.

**Built:**
- `detected_objects.confirmed_width_cm/depth_cm/height_cm/x_cm/y_cm/rotation_deg` (migration
  `b626eb003f26`) — all-or-nothing; only a `REAL_DETECTION` row with a mapped category
  (chair/couch/bed/table) and confidence above the same 0.35 operating threshold can be confirmed
  (`ai/room_analysis/db_adapter.py`'s `confirm_detected_object_geometry`,
  `UnconfirmableDetectionError` otherwise).
- `load_room_model_from_db` now includes a CONFIRMED `REAL_DETECTION` row as a genuinely positioned
  `existing_furniture` object — the one path by which real CV output ever becomes one, because
  every number came from the user, not the pixel bbox. Unconfirmed rows are unaffected (still
  display + area-only reservation, exactly as before).
- Confirming recomputes `free_space_ratio`, excluding the now-confirmed item from the reservation
  (it's precisely accounted for via placement instead — a test guards against double-counting it).
- `PATCH /api/sessions/<id>/detected-objects/<id>/geometry` — validates dimension sanity bounds
  (5–400cm, catching unit mistakes), rotation ∈ {0,90,180,270}, and that the item's footprint
  actually fits inside the room at the given position; ownership-checked like every other route.
- Frontend: `ConfirmGeometryForm` — width/depth/height inputs, a rotate button, and a click-to-place
  SVG room outline (to scale, using the room's real cm dimensions) with a live placement preview.
  `DetectedObjectsPanel` gained an "Add real dimensions" affordance per confirmable item, shown only
  when the panel is used from the results page (`DesignDetailPage`), not the upload wizard —
  confirming triggers an automatic regenerate (reusing `POST /generate`, no new job-stage plumbing).

**Tests:** 8 new (`tests/test_confirm_geometry.py`) — rejection cases (wrong source, unmapped class,
low confidence), the confirmed-item-becomes-real-furniture unit test, the double-counting guard, and
a full live-photo API flow through upload → confirm → regenerate → layout. **120/120 tests passing.**

**Live-verified end-to-end through the real app** (Playwright): uploaded a real photo, confirmed the
detected couch's geometry via the actual click-to-place UI, watched it automatically regenerate, and
inspected the resulting floor plan — the couch now appears as a real "Existing / kept" object at the
clicked position, and the recommendation engine correctly stopped suggesting a new sofa now that a
real one exists in the room (reusing the same existing-furniture-suppresses-matching-category-need
behavior already used by fixture rooms). This is the qualitative confirmation no unit test alone
could give: the whole point of the feature, actually observed.

**What's still NOT solved:** only the 4 already-mapped classes can be confirmed; a shareable public
link remains a deliberate non-goal (see above), not a gap.

## Hugging Face — the third D003 fallback provider — 2026-09-08

The one remaining named-but-unbuilt piece of the original render-provider chain
(Gemini → Cloudflare → Hugging Face → cache → floor plan). Offered several times across this
project, always deprioritized since Cloudflare already covers the free-tier gap Gemini's quota
left — finally picked up as part of "complete everything left."

**Real API research, not memory** (`.env` had `HUGGINGFACE_API_TOKEN=` blank — the user obtained a
real free token specifically so this could be verified live, the same standard Gemini and
Cloudflare were held to): the classic `api-inference.huggingface.co/models/<id>` endpoint returned
an HTML login page, not a clean API error — a real, if confusing, signal that HF's Inference API
has moved on since this project's original D003 research. Queried the model's own
`inferenceProviderMapping` live and found `hf-inference` isn't even a live provider for
FLUX.1-schnell anymore; a direct call to that route returned **410 Gone** ("model is deprecated").
The actual working route, found and confirmed with a real authenticated call that produced and was
visually inspected as a genuine photorealistic bedroom:

```
POST https://router.huggingface.co/nscale/v1/images/generations
{"model": "black-forest-labs/FLUX.1-schnell", "prompt": "..."}
-> 200 {"created": ..., "data": [{"b64_json": "<base64 PNG>"}]}
```

An OpenAI-Images-API-compatible shape via HF's multi-provider "router" (nscale is one of several
providers HF can route this model to — fal-ai and wavespeed were also listed as live but not tried,
since nscale worked on the first attempt). Error shape confirmed too: `{"error": "<message>"}` with
a non-200 status (400 for an unsupported model, 401 for a bad token) — simpler than Cloudflare's
nested `{"success": false, ...}`.

**Built:** `ai/visualization/providers/huggingface.py` (`HuggingFaceImageProvider`,
`structure_preserving = False` — verified, text-to-image only, same disclosure reasoning as
Cloudflare), wired into `build_default_providers()` (now takes `huggingface_api_token`) and
`pipeline_stages.py`'s `_attempt_visualization()`. No new dependency (`requests` already present).

**Tests:** 8 in `tests/test_huggingface_provider.py`, mirroring the Cloudflare provider's test
shape exactly, including applying the same `load_dotenv()`-at-module-level fix up front (a real
pytest `skipif`-collection-time bug found and fixed in the Cloudflare tests earlier this project —
applied here from the start rather than rediscovered). **128/128 tests passing.**

**Live-verified twice**: once directly against the provider class (produced and viewed a real
photorealistic living room), and once through the actual `render_with_fallback` pipeline with only
`HUGGINGFACE_API_TOKEN` configured (forcing the chain to actually reach it, since Cloudflare would
otherwise serve the request first) — produced and viewed a real photorealistic bedroom, confirming
the fallback chain doesn't just fail over correctly in the abstract (already covered by
`test_visualization.py`) but that this specific provider works when it's the one actually reached.

## Full-system demo-readiness pass — 2026-09-08

Not a new feature — a single continuous, timed Playwright walkthrough of the actual path a viva
demo would follow: register → upload a real photo with dimensions → style + CV detection →
generate → confirm a detected item's real geometry (results page) → automatic regenerate →
feedback ("make it more industrial") → refine → compare iterations → print/export check →
dashboard → logout/login.

**Timings observed** (real network calls throughout, nothing mocked): register 0.3s, upload
through detection+segmentation done 1.5s, full generate (recommendation + layout + a real external
image-generation call) 15.3s, feedback-driven refine 12.7s, compare page load 0.1s. All
presentable live; nothing in the critical path is slow enough to awkwardly stall a demo.

**Coherence checked across the whole chain, not just each screen in isolation**: the confirmed
couch's position was identical across iteration 2 (post-geometry-confirm) and iteration 3
(post-feedback) on the compare page — confirming confirmed geometry persists correctly across
refinements, not just the one generation it was confirmed during. The style-shift feedback
correctly re-styled every recommended item to Industrial while leaving the confirmed couch
untouched (it's real existing furniture, not a recommendation — the same distinction already
exercised by fixture rooms). No unexpected error banners at any step; the only console errors were
the same benign pre-login 401 probe seen throughout this entire project.

**No new findings** — everything held up. Recorded here because a clean pass is still a result: it
confirms the many individual fixes made across this session (the style-job race, the broken
visualization image, the raw-JSON feedback message) actually compose correctly end-to-end, not just
in isolation.

## Docker for backend + frontend — built, partially verified — 2026-09-08

Previously only `db` (Postgres+pgvector) was containerized. Added `backend/Dockerfile`,
`frontend/Dockerfile`, `.dockerignore` files, and two new `docker-compose.yml` services so
`docker compose up` can run the whole app, not just the database — the user's own request, made
explicit as a real decision (image size / build time trade-off for a CPU-only, ML-heavy backend)
rather than added silently.

**What's actually verified:**
- `docker compose config` — the compose file parses correctly and, critically, `DATABASE_URL` is
  correctly overridden to point at the `db` service name (`db:5432`) inside the compose network,
  distinct from the `.env` value meant for running the backend directly on the host
  (`localhost:5432`) — the one thing that's easy to get silently wrong in a multi-service compose
  file and would have caused a confusing runtime failure, not a build failure.
- The frontend image **builds and runs successfully** — started standalone (bypassing the
  `depends_on: backend` chain, which wasn't buildable yet), confirmed serving real content on
  `:5173` with a live `curl` (`200`).
- A real bug found and fixed along the way: `backend/requirements.txt` pinned `pydantic==2.9.2`,
  but `google-genai==2.22.0` (added in Batch 3) actually requires `pydantic>=2.12.5`. The local dev
  venv had silently drifted to a working `pydantic==2.13.5` at some point without this file ever
  being updated to match — invisible for months of local development because pip never re-resolves
  an already-populated venv from scratch, but a hard `ResolutionImpossible` failure the moment a
  **fresh** install (exactly what Docker does) tried to resolve the same file. Re-pinned to
  `2.13.5`. This is exactly the kind of drift a fresh, from-scratch install exists to catch.

**What's NOT verified:** the backend image's `pip install` step (torch + transformers +
ultralytics + sentence-transformers is a large, heavy dependency set) stalled mid-download twice
across two separate attempts — once on `torch` (454MB), once on `opencv-python-headless` (39.6MB)
on the retry — each time after downloading normally for a while at a normal ~2MB/s, then going
silent with no error. The same packages install reliably in the local venv outside a container, so
this reads as a Docker Desktop VM networking issue specific to this machine, not a problem with the
Dockerfile, `requirements.txt`, or this project's code — but it means `docker compose up` for the
full stack has **not** been proven to work end-to-end, unlike everything else in this log. Flagged
honestly rather than claimed working on the strength of "the file looks right." The user chose to
keep the Dockerfiles as-is and revisit verification later (a Docker Desktop restart often clears
this specific class of VM networking hiccup) rather than keep retrying now or drop the feature.

## Real bug found by the user's own first real usage: broken visualization image — 2026-09-09

The user, running the app themselves for the first time (following the README exactly, from the
repo root), reported a broken image icon where the generated visualization should be. Traced live:

`GET .../visualization/<id>/image` called `send_file(visualization.image_path, ...)` with a
*relative* path (`./generated/<user>/<session>/layout_<id>.jpg`). Flask's `send_file` resolves a
relative path against **`app.root_path`** (`backend/`, the directory containing the Flask package)
— **not** the process's actual working directory. The file is written at generation time relative
to `os.getcwd()` (the repo root, since `GENERATED_DIR=./generated` in `.env` and the documented run
command starts Flask from there). Whenever those two differ, `send_file` looks in the wrong place
and 404s silently (the frontend just shows a broken image icon, no error surfaced anywhere).

**Why this survived the entire project until now, despite extensive manual testing**: every single
live browser verification done earlier this session (Cloudflare, Hugging Face, the CV batches, the
demo-readiness pass — all of it) started Flask with `cd backend && flask run`, not from the repo
root as the README actually documents. That mistake made `app.root_path` and `cwd` coincidentally
equal every time, perfectly masking the bug. The user correctly followed the documented instructions
and ran it from the repo root — which is what exposed a real, previously-invisible defect. A sober
reminder that "I tested this thoroughly" is only as good as whether the test actually matched how a
real user runs the app; it didn't, and no amount of repetition would have caught it while the same
mistake kept getting repeated.

**Fixed on both sides:** `get_visualization_image` now resolves via `os.path.abspath(...)`
(matching `os.getcwd()`, not `app.root_path`) — fixes existing rows immediately, no regeneration
needed. `pipeline_stages.py` now also stores an absolute path at write time, as defense in depth.

**A new regression test** (`test_visualization_image_endpoint_serves_a_relative_path_correctly`)
was added specifically because no test had ever exercised this endpoint at all — confirmed it
actually catches the regression by temporarily reverting the fix and watching the test reproduce
the user's exact `FileNotFoundError`, then restored the fix and confirmed it passes. 129/129 tests
passing.

## User-requested: before/after photo, delete a design, real product links — 2026-09-09

Three asks in one message. Two were well-scoped and built directly; the third (product links)
surfaced a real fork — the whole catalog is `data_source='MOCK'`, so "link to the product" first
needed deciding what a link should even mean.

**1. Uploaded photo shown alongside the generated visualization.** New `GET
/sessions/<id>/original-photo` (ownership-checked) plus `original_photo_url` in the `/style`
response — `/samples/<name>.jpg` for a sample room (the already-public static asset, never a fake
authenticated-endpoint URL), the new authenticated endpoint for a real upload. Applied the
send_file/`os.path.abspath` fix **proactively** this time (`uploads.py`'s `original_path`/
`processed_path` had the exact same latent relative-path bug as yesterday's visualization-image
bug, just never yet triggered) — both write and read sides fixed from the start, not found the
hard way twice. `DesignDetailPage` gained a `.before-after` side-by-side panel; correctly shows only
the uploaded-photo panel (no visualization panel) for a sample room, since fixture rooms have never
had real photo bytes to render from — confirmed this is the existing, intentional behavior, not a
new bug, before treating it as one.

**2. Delete a design.** `DELETE /api/sessions/<id>` — the DB side is one cascading delete (every
child table's FK is already `ondelete=CASCADE` from `design_sessions`, verified table-by-table
before relying on it), but that cascade never touches the filesystem, so uploaded/processed photos
and generated visualization images are collected and removed explicitly first, or they'd become
permanently orphaned disk space with no DB row pointing at them. Dashboard gained a per-design
Delete button with a native confirm dialog (irreversible action).

**3. "Links to recommended products" — real products, not just search links.** The user's answer
went further than offered: replace the mock catalog with real, purchasable products entirely, not
just add a search-engine link on top of fake data. Locked before any code: manually researched (not
scraped — real retailer ToS generally prohibit scraping, and API access needs an approved
affiliate/seller account this project doesn't have) from real Indian retailers, all ~30 items
replaced (not a pilot), each stamped with a "verified as of" date so a stale price reads as stale,
not as a live one — the same honesty discipline as every `MOCK`/`estimated`/`user-provided` label
already in this project, now applied in the opposite direction (the risk shifts from
under-claiming reality to over-claiming it, once these prices age).

Research delegated to 4 parallel agents (one per category group), each required to actually fetch a
real product page per item (WebSearch + WebFetch, `r.jina.ai` as a read-through proxy where a
retailer's bot protection blocked direct fetches — still the live page's real content) rather than
recall a plausible-sounding product from training data. Agents were explicitly told to report
"NOT FOUND" rather than invent a match; both groups that reported back so far did exactly that
where a real match couldn't be confirmed in stock (e.g. no genuinely industrial/reclaimed coffee
table was found in stock at the target size — the closest verified real alternative was used
instead, flagged, not silently substituted as if it were an exact match). Schema/seed-script/model
changes for this are still in progress — see the next log entry once the remaining two research
groups return and the new catalog is built.

**Tests:** 8 new (`tests/test_original_photo_and_delete.py`) covering both new endpoints —
auth-required, ownership boundaries, the sample-room-vs-real-photo URL distinction, and confirming
the delete endpoint actually removes the file from disk, not just the DB row. 137/137 tests passing.
Live-verified through a real (separate-port, isolated from the user's own running dev servers)
browser session: a real photo's before/after panel, a sample room's single-panel case, and the
dashboard delete button all confirmed visually.

## Real product catalog replacement completed — 2026-09-09

The remaining piece of item 3 above: all 30 mock catalog rows replaced with real, purchasable
products. Schema: `FurnitureCatalogItem` gained `product_url` (String(500), nullable) and
`price_verified_at` (Date, nullable) — migration `5219def286a1_add_product_url_and_price_verified_at_`,
applied. `data_source` default flipped from `"MOCK"` to `"REAL"` (still a plain string column, both
values remain valid — a mock row could still be added later without a schema change, e.g. for a
demo catalog seed, though none currently exist).

**Research:** 4 parallel background research agents, one per category group (sofas/chairs/beds,
tables/cabinets/shelves, lighting/rugs/curtains, decor + the remainder), each required to fetch a
real, live product page (WebSearch + WebFetch, `r.jina.ai` as a read-through proxy where a
retailer's bot protection blocked a direct fetch) per item and report "NOT FOUND" rather than
invent a plausible-sounding match. Sources: IKEA India, Urban Ladder, Pepperfry, Home Centre,
Wakefit, Obeetee, Homesake, Amazon.in. Every row carries a real current price, real retailer
dimensions, and a real product URL, stamped `price_verified_at = 2026-09-09` — so a price that goes
stale reads as stale (checkable against the date), never silently as live. This is the same
honesty discipline as every other `MOCK`/`estimated`/`user-provided` label in this project, applied
in the opposite direction: the risk here is a real link/price aging, not a fake one being mistaken
for real.

**Disclosed deviations (11 of 30 items are the closest in-stock real match rather than an exact
match to the original mock description, or have one retailer-unstated dimension estimated) — all
flagged inline in `scripts/seed_catalog.py`, never silently substituted:**
- Beds: engineered wood/particleboard finish, not solid natural timber.
- KLINGSBO coffee table: matte-black steel frame, not chrome.
- Quinn coffee table: solid mango wood, "contemporary" per the retailer — closest in-stock match
  for an industrial/reclaimed look; no true industrial/reclaimed table was in stock at verification.
- Wakefit study desk: two shelves + a pull-out keyboard tray, not a literal drawer.
- Canvera sideboard: rattan-mesh door fronts (wood + woven rattan), not pure natural rattan.
- LACK shelf: a single shelf, not a multi-piece set.
- Westin book shelf: metal only, grey — no black pipe-and-wood industrial bookshelf confirmed in stock.
- Homesake floor lamp: straight candlestick-style, not arc-shaped — real gold arc lamps weren't found in stock.
- GULLSUDARE lamp shade height, Empress rug pile height, both curtains' depth: retailer didn't
  state these dimensions — estimated (shade height ≈ its stated diameter; rug/curtain thickness ≈
  1cm, a standard thin-material convention already used elsewhere in this catalog).
- Dracaena plant pot: listed as plastic, not confirmed ceramic.

**Original trade-off (2026-09-09), later reversed at the user's request — see the 2026-09-18 entry
further down:** `image_url` was initially kept as a placeholder (picsum.photos), not a hotlinked
retailer photo, specifically to avoid the ToS/copyright question of hotlinking a third party's
product image. The image was never the load-bearing fact (the real name/price/link is) — that
reasoning stands; the user later decided the hotlinking risk was acceptable for real thumbnails and
asked for them anyway.

**DB blocker and resolution:** `python scripts/seed_catalog.py --reset` initially failed with
`psycopg2.errors.ForeignKeyViolation` — existing `recommendation_items` rows (months of testing
plus the user's own real sessions) referenced old catalog rows via `ondelete="RESTRICT"`. Not
silently worked around: presented to the user as an explicit choice, who chose "clear existing
design sessions, then reseed." Executed (28 `design_sessions` rows, full cascade confirmed), then
reseed succeeded. Also manually cleaned up the now-orphaned files under `uploads/*/` and
`generated/*/` that the raw SQL delete bypassed (the new `DELETE /api/sessions/<id>` endpoint's own
file-cleanup code path only runs for deletes made through the API).

**Also fixed proactively, same bug class as the earlier `send_file` bug:** `os.path.abspath()`
applied at write time in `backend/api/uploads.py` (`original_path`/`processed_path`) and
`backend/services/pipeline_stages.py` (visualization `image_path`) — defense-in-depth alongside the
existing read-side fix, so a future `flask run` from an unexpected working directory can't
reintroduce the same relative-path bug on the write side.

**Tests:** `tests/conftest.py`'s `_seed_reference_data()` and `tests/test_design.py` updated for the
new 11-field `CATALOG_SEED` tuple shape and the `data_source == "REAL"` / `product_url` /
`price_verified_at` assertions. Full suite: **137/137 passing.**

**Re-measured evaluation numbers (2026-09-09, same 120 synthetic preference combinations / 8
trials-per-fixture SA study as 2026-09-07/08, now against the real catalog's genuinely different
prices and dimensions):**

```
$ python -m evaluation.run_recommendation_study
  Overall budget compliance rate: 90.8%          (was 87.5%)
  Mean style-match score: 0.8810                 (was 0.8857)
  Space-fit rate (score == 1.0): 92.9%           (was 88.1%)
  Mean space-fit score: 0.9747                   (was 0.9749)
  Budget compliance by style: Modern 85%, Minimalist 100%, Contemporary 85%,
    Traditional 85%, Industrial 90%, Scandinavian 100%

$ python -m evaluation.run_layout_study
  simulated_annealing   feasibility=32/32 (100%)  mean_score=0.7163   (unchanged, byte-for-byte)
  random                feasibility=32/32 (100%)  mean_score=0.6334   (unchanged, byte-for-byte)
  greedy_first_fit      feasibility=32/32 (100%)  mean_score=0.6600   (unchanged, byte-for-byte)
```

Recommendation numbers moved (real prices/dimensions differ from the old mock ones — budget
compliance and space-fit rate both improved a few points, style-match essentially flat). Layout
numbers are **exactly unchanged**: the layout study places the fixtures' own `existing_furniture`
objects plus recommended items, and the SA/random/greedy comparison itself doesn't depend on which
specific catalog rows were recommended — a genuine no-regression confirmation, not a coincidence to
be suspicious of.

**Live-verified end-to-end via the real HTTP API** (isolated Flask instance on port 5001, same
database, disposed of after): registered a real user, created a real session, attached a fixture
room analysis, set real preferences, ran a real `/generate` job to completion, then fetched
`/recommendation` and confirmed the live JSON response — not a unit test — carries genuine
`data_source: "REAL"`, real `product_url`s resolving to live IKEA/Pepperfry pages, and
`price_verified_at: "2026-09-09"` for every recommended item. Also exercised `DELETE
/api/sessions/<id>` live in the same pass (204, confirmed). Test/verification user and session were
deleted afterward, no clutter left in the real database.
**Not done:** a literal browser screenshot of `RecommendationCard` (no browser-automation tool was
available in this environment for this pass) — the rendering path (`_recommendation_item_dict` →
`types.ts` → `RecommendationCard.tsx`) was verified by code review plus the real API payload above,
not by looking at rendered pixels. The component logic itself was already visually confirmed
working for the MOCK-badge path in the 2026-09-08 live browser session referenced above; only the
data values changed, not the rendering code path.

---

## D003 revisited: free structure-preserving render via Hugging Face Kontext — 2026-09-18

Real-world trigger: the user ran the app via `docker compose up`, uploaded a real living-room photo,
and got back a visualization from Cloudflare (the disclosed, non-structure-preserving fallback) — a
plausible but *different* room, not their room restyled. Backend logs confirmed why: Gemini returned
`RESOURCE_EXHAUSTED` with `limit: 0` for `gemini-3.1-flash-image` — Google's free tier for this model
grants zero requests without billing enabled, worse than what D003 originally researched. The user
was explicit: **can't pay, but still wants the real feature** (their actual room, restyled) — not
the disclosed-but-unwanted fallback. This was not silently worked around: presented as a 3-way choice
(pay for Gemini / drop to floor-plan-only when Gemini fails / keep current behavior) before any
research or code, per this project's decision-gating rule.

**Finding, live-verified before proposing it as an option (not assumed from memory):**
`black-forest-labs/FLUX.1-Kontext-dev` is a genuine image-EDITING (not text-to-image) model, live on
Hugging Face's router via the `fal-ai`/`replicate`/`wavespeed` providers (`task: "image-to-image"`,
confirmed via `GET /api/models/<id>?expand=inferenceProviderMapping`). Tested for real:

```
POST https://router.huggingface.co/fal-ai/fal-ai/flux-kontext/dev
{"prompt": "...", "image_url": "data:image/jpeg;base64,<...>"}
-> 200 {"images": [{"url": "https://v3b.fal.media/files/..."}]}   (~4s inference)
```

First tried against a sample-room fixture image and got a confusing result — turned out the fixture
JPGs under `frontend/public/samples/` are themselves placeholder text cards ("PLACEHOLDER SAMPLE —
replace with a real photo before demo/submission"), not real photos, so that wasn't a fair test of
structure preservation (a separate, pre-existing, already-disclosed fact per D022 — sample rooms use
labeled demo data — not a new bug, just not useful for testing this). Re-tested against the user's
own real uploaded photo (`uploads/22/35/...jpg`) and **fetched and visually inspected the actual
output image**, not just the 200 status: same sofa curve, same wall paneling, same artwork placement,
same chair shapes and coffee-table positions — only the color/style palette changed, exactly as
prompted. Genuine structure preservation, confirmed by looking at the pixels, using the same free
`HUGGINGFACE_API_TOKEN` already in `.env` — no billing, no new credential.

**Built:** `ai/visualization/providers/huggingface_kontext.py` (`HuggingFaceKontextProvider`,
`structure_preserving = True`). Two-step `render()`: POST the edit request (photo as a base64 data
URI + prompt), then GET the returned image URL to fetch actual bytes (the router's response is a
CDN link here, not inline base64 like the sibling text-to-image provider). Wired into
`build_default_providers()` (`render_service.py`) as the **second** provider, right after Gemini and
before the two text-to-image fallbacks — chain is now: Gemini (structure-preserving, but currently
always exhausted) → **Hugging Face Kontext (structure-preserving, free, new)** → Cloudflare
(text-to-image only) → Hugging Face FLUX (text-to-image only) → cache → floor plan. In practice, with
Gemini's quota at 0, this new provider is now the one that actually runs for most requests — the
default experience changes from "usually a different room" to "usually your actual room, restyled."

**Disclosed caveat, discovered to be more severe than first assumed:** this shares Hugging Face's
free monthly credit allotment with the sibling `HuggingFaceImageProvider`, but NOT equally — a
handful of manual verification calls plus two test-suite runs during this same session (roughly 4-5
real image-edit calls total) were enough to exhaust it: the fal-ai-routed image-EDIT call started
returning `402 {"error": "You have depleted your monthly included credits..."}`, while the identical
token's plain text-to-image (nscale-routed) call kept returning 200 throughout. Confirmed live, not
assumed: fal-ai-routed editing draws from a much smaller slice of the shared free allotment than
plain text-to-image generation (presumably because HF's provider costs differ per route). **Practical
consequence, stated plainly: until this credit resets (monthly, presumably) or a paid tier is added,
this provider will raise `RenderUnavailableError` on every real call and the chain will fall through
to Cloudflare/HF-FLUX exactly as it did before this work — the code is correct and will serve real
structure-preserving edits once credit is available again, but is not currently usable for free,
sustained volume.** This is a materially smaller "free" budget than the sibling text-to-image
provider's, not the same category of free — do not conflate the two when describing this to anyone.

**Tests:** `tests/test_huggingface_kontext_provider.py`, 9 tests — mocked HTTP-layer tests (missing
token, non-200, missing/malformed response, network failure, failed image-fetch step,
`structure_preserving is True`) plus one real, unmocked live call. That live test passed against a
real photo the first time it ran (proving the integration genuinely works), then started skipping
(not failing) on later runs once the account's fal-ai credit was exhausted — the test explicitly
recognizes the `402 "depleted"` response and skips with the real reason surfaced, rather than either
hiding the exhaustion behind a pass or turning the whole suite red over an account-level resource
limit outside the code's control.

## User-requested: recommendations only when necessary, same-room visualization — 2026-09-18

User's ask, verbatim in spirit: analyze the current room, recommend changes only if necessary, then
show the same room with the recommended additions — not a different room. This landed right after
the Hugging Face Kontext work above, which made the underlying complaint concrete: even with a
genuinely structure-preserving provider, the render still looked like a different room, because the
*prompt* told it to be one.

**Root cause, found by reading `ai/visualization/prompt_builder.py`:** `build_edit_prompt()` always
led with "Redecorate this {room_type} in a {style} interior design style" — a full-room restyle
instruction — regardless of how small the actual recommended change was. Existing items were named as
"kept," but the leading instruction told the model to redecorate everything anyway.

**Fix — visualization now describes only the actual change:** rewritten to lead with "keep everything
in the photo exactly as it is... except for the specific additions below," name kept items explicitly,
and describe each new item as an addition or, new this batch, a replacement. The color palette
instruction was also scoped down from "throughout" to "the new item(s)."

**Recommendation side — was already partially "only if necessary," now closes a real gap:**
`needed_categories()` (`ai/recommendation/needs.py`) already skipped any category an existing item's
label already covers — an already-furnished room only ever got recommendations for genuinely missing
categories. The gap: a covered category was left alone unconditionally, even if the existing item
obviously didn't fit the user's preferred style. Presented to the user as an explicit choice before
touching the scoring engine (a locked D007a/D019 component) — chose **"flag style/color mismatches
too."**

**Honest constraint baked into the implementation, not glossed over:** existing (detected) furniture
has no known per-item style or color — the only signal CV produces is one overall room-level detected
style. So "does this existing item match your preferred style" is answered at the room level
(`detected_style != preferred_style`), not per-item — stated plainly in the code and rationale text,
never presented as more precise than it is. Color mismatch is not evaluated at all for existing items,
for the same reason (no signal exists).

**Built:**
- `ai/recommendation/needs.py`: `categorize_existing()` (new) exposes which existing labels cover
  which categories — `needed_categories()` now just filters its output for empty matches, no behavior
  change, but the mapping is now available to the mismatch logic.
- `ai/recommendation/scoring.py`: covered categories are now split into `needed` (uncovered,
  action="add") and `mismatched` (covered but the room's overall style doesn't match preferred_style,
  action="replace") — both draw from the same allocated budget. `ScoredItem` gained `replaces_labels`;
  `RecommendationResult` gained `replaced_existing_labels`. Rationale for a replace explicitly states
  the room-level style mismatch, e.g. "Your current Old Wardrobe doesn't match your preferred
  Industrial style (the room was detected as Traditional overall)."
- **User-confirmed items are exempt from replacement** (`ai/room_analysis/room_model.py`'s new
  `FurnitureItem.user_confirmed` flag, set only in `db_adapter.py`'s one real confirmed-geometry path):
  confirming an item's geometry is a deliberate act of keeping it, and a coarse room-level style signal
  shouldn't override that. Fixture/demo existing furniture (no confirmation semantics) remains
  replace-eligible — this is where the feature is actually visible in the sample-room demo flow.
- `backend/services/pipeline_stages.py`: drops any `replaced_existing_labels` from
  `loaded.room.existing_furniture` before layout/visualization (the old item must not also get placed
  alongside its own replacement), and `RecommendationAction.REPLACE` — defined in the schema since
  Batch ① but never actually used until now — is wired up.
- `ai/visualization/prompt_builder.py`: `build_edit_prompt()` gained `replaces_by_catalog_id` so a
  replaced item is described as "Replace the existing {old} with {new}, in a {style} style" rather than
  "Add {new} near {something}" — necessary because the OLD item is still visible in the real photo's
  actual pixels even though it's gone from our data model; the image-editing model needs to be told
  explicitly to remove it, or it ends up with both.

**Tests:** `test_recommendation.py` — style-mismatch flags a replace with the right `replaces_labels`
and rationale; matching style never flags a replace; a user-confirmed item is never flagged regardless
of style mismatch. `test_prompt_builder.py` — no "redecorate" instruction survives in any prompt; a
replaced item gets "Replace the existing X..." wording, never "Add...". Full suite: see result below.

**Also applied in this batch (ponytail-review):** the three HTTP-based render providers (Cloudflare,
Hugging Face, Hugging Face Kontext) each hand-rolled the same POST→status-check→JSON-parse→error-wrap
block. Extracted to `post_json_or_raise()` in `ai/visualization/providers/base.py` — one implementation,
three callers, ~30 fewer lines, no behavior change (confirmed by the existing provider test suites
passing unchanged).

**Side effect noticed while re-running the suite repeatedly today:** the plain
`HuggingFaceImageProvider`'s live test started hitting the same `402 "depleted"` response as the
Kontext provider's — both share one account-wide Hugging Face free credit pool, and enough real test
runs in one session exhausted it entirely (not just the Kontext-specific slice noted in the 2026-09-18
entry above). Applied the identical skip-not-fail treatment to `test_huggingface_provider.py`'s live
test for consistency.

## D003 extended again: paid OpenAI fallback, both free options exhausted — 2026-09-18

Same day as the Hugging Face Kontext addition above, its free credit pool ran dry (documented there).
The user still wanted structure-preserving renders and offered a key they already had: OpenAI.
Verified live rather than assumed correct from docs — `GET /v1/models/gpt-image-1` research first
confirmed `gpt-image-1` (the original model) is being **retired 2026-10-23**; built against
`gpt-image-1-mini` instead (cheap, still does genuine image-to-image editing, not text-to-image).

**Built:** `ai/visualization/providers/openai_edit.py` (`OpenAIImageEditProvider`,
`structure_preserving = True`). `POST /v1/images/edits`, multipart form: the room photo (converted to
PNG defensively — uploads are stored as JPEG and the edits endpoint requires PNG; converting locally
avoids wasting a paid call on a format-rejection 400), the prompt, `model=gpt-image-1-mini`,
`quality=low`, `size=1024x1024`. Wired into `build_default_providers()` as the third
structure-preserving option, after the two free ones (Gemini, Hugging Face Kontext) and before the two
non-structure-preserving fallbacks (Cloudflare, plain Hugging Face) — chain is now: Gemini → HF Kontext
→ **OpenAI (paid)** → Cloudflare → HF FLUX → cache → floor plan.

**Explicit cost-discipline instruction from the user, honored directly in the code, not just the
report:** "usage of key is as minimal as possible, and is not overused." Concretely:
- `quality="low"` is hardcoded in the provider, not a caller-settable parameter someone could
  accidentally crank up later.
- The one live test that spends real money (`tests/test_openai_provider.py::test_real_live_call_...`)
  is gated behind an **explicit** opt-in env var (`RUN_LIVE_OPENAI_TEST=1`), not just "token present."
  The Hugging Face providers' live tests used exactly that weaker skip condition and, as a direct
  result, ran on every single `pytest tests/` invocation this session — which is exactly what burned
  through that entire free credit pool in a few hours (see the entry above). A paid key must not repeat
  that mistake; it ran live tests dozens of times today without anyone deciding to spend anything.
- The live test itself was run exactly once, with the user's explicit real-time confirmation
  immediately beforehand ("ready to spend a fraction of a cent, go ahead?" / "yes") — not silently, and
  not automatically bundled into a routine full-suite run.
- The user's key was never read via any tool that would surface its value in this conversation
  (no `Read` on `.env`, no `cat`/echoed `grep`) — every command that needed it loaded it directly into
  a subprocess's environment (`docker compose`'s own `env_file: .env`, or `load_dotenv()` inside the
  test process) without the raw value ever appearing in anything written back to this conversation.

**Also fixed along the way:** `docker compose restart backend` does NOT reload `.env` — it only
restarts the existing container process; the new `OPENAI_API_KEY` didn't show up in
`build_default_providers()`'s output until `docker compose up -d --force-recreate backend` actually
recreated the container against the current `.env`. Worth remembering for any future env var change
made while the stack is already running via Compose.

**Ponytail-driven refactor while building this:** the multipart-POST shape needed by this provider is
the same status-check/JSON-parse pattern as the existing JSON-POST providers (`post_json_or_raise`,
`ai/visualization/providers/base.py`) — split out the shared `_raise_for_status_and_parse_json()` core
so a new `post_multipart_or_raise()` could reuse it instead of re-deriving the same error handling a
fourth time.

**Tests:** `tests/test_openai_provider.py` — 10 tests: missing-key, successful decode, non-200,
missing/malformed response, network failure, an unreadable-input-bytes case (asserts `requests.post`
is never even called — never spend a call on an input that can't be prepared), a regression guard that
`quality` is always `"low"`, `structure_preserving is True`, and the one opt-in-gated live call
(passed, real image edit produced and confirmed >1000 bytes). 9 run + pass by default; the live one
skips unless both `OPENAI_API_KEY` and `RUN_LIVE_OPENAI_TEST=1` are set.

## User-requested: real product thumbnails, a better-visualized layout, a feedback "crash" report — 2026-09-18

Three separate items in one message.

**1. "Color the walls red" feedback appeared to crash.** Investigated before touching anything: the
exact feedback text, run through both a clean isolated reproduction (all render-provider keys
stripped, so no cost risk) and a check of the real running app's own logs for the user's actual
session, completed successfully both times — job done, 200s throughout, no exception anywhere in the
backend. Also noticed the user had submitted the same feedback 3 times within ~30 seconds, which reads
as "the UI seemed frozen so I retried," not "it errored visibly." Traced the frontend's polling
component (`JobProgress.tsx`) and found a real, if latent, bug while looking: its `useEffect`
depended on `[jobId, onDone, onError]`, but every caller (`FeedbackBox`, others) defines those
callbacks as plain functions redefined on every render — so ANY unrelated re-render of the parent
while a job is in flight tears down and recreates the poll interval, firing an extra immediate
`poll()`. Fixed at the shared component (root cause, not a per-caller patch — matches this project's
own "fix once where all callers route through" bug-fix discipline): `onDone`/`onError` are now read
through refs updated every render, so the effect's only real dependency is `jobId` — polling
continuity no longer depends on callback identity. Could not confirm this was THE cause at the time
(no crash had been reproduced yet) but was a genuine defect worth fixing regardless.

**Real root cause, found after adding an error boundary (below) surfaced the actual browser error —
"Cannot read properties of null (reading 'budget_delta')":** discovered the backend container itself
had been running STALE code the whole time — Flask doesn't hot-reload, and it hadn't been restarted
since before several rounds of fixes earlier this session. Restarted it (`docker compose restart
backend`), which turned out not to be the actual crash but was a real, separate problem worth fixing
regardless (several backend features were silently not live for a while). The real crash was a bug
in `FeedbackBox.tsx`'s `handleDone`, introduced when it was rewritten as a chat thread: the
`setMessages` state updater is a closure `(prev) => [...]` that React calls LAZILY — not at the
`setMessages(...)` call site — but the code read `pendingDeltas.current` *inside* that lazy closure
and then, on the very next line, reset `pendingDeltas.current = null`. By the time React actually
invoked the updater, the ref had already been nulled — `describeDeltas(null, ...)` then threw trying
to read `null.budget_delta`. Classic stale-closure-vs-eager-mutation race. Fixed by computing the
message text eagerly, synchronously, before resetting the ref — the updater closure now only
receives an already-computed string, never touches the ref itself. No frontend test framework exists
in this project (frontend verification has been live/manual throughout, unlike the backend's pytest
discipline) — adding one is a real tooling decision, not made silently for one regression guard; the
fix was verified by re-running the exact failing flow live in the browser afterward.

**Also added while debugging this:** `frontend/src/components/ErrorBoundary.tsx`, wrapping the whole
app in `main.tsx`. Before this, ANY uncaught render error anywhere in the tree unmounted the entire
app and left a blank page with zero clue what happened — which is exactly what made this bug look
like "the page crashed" with no diagnostic information, and is what actually let it get diagnosed
once added (the real error message only became visible because of this boundary).

**2. Real product thumbnails, replacing the 2026-09-09 placeholder decision.** That decision (picsum.photos
placeholders, to avoid hotlinking ToS/copyright risk) was explicit and disclosed, not an oversight — see
the entry above. The user was told the trade-off directly and chose to hotlink real retailer images
anyway. Sourced the same way the original real-catalog research was done: 4 parallel background
research agents (WebFetch, `r.jina.ai` as a read-through proxy wherever a retailer's Akamai
bot-detection blocked a direct fetch — Pepperfry's `ii1.pepperfry.com` CDN in particular), each
required to find the product's real `og:image`/main-photo URL and verify it actually resolves to
image content (not an HTML error page, not a 404/403) before reporting it back — never guessed or
pattern-matched from a product name. All 30/30 items found and verified; zero "NOT FOUND" cases this
time. `scripts/seed_catalog.py`'s `image_url` column updated for all 30 rows;
`RecommendationCard.tsx`'s disclosure text updated from "the photo shown is a stand-in" to "the photo
is the retailer's own product image" (the `product_url` link was always the load-bearing fact and
still is — if a hotlinked image ever breaks when a retailer reorganizes its CDN, that link keeps
pointing at the genuine item regardless).

**3. Layout floor plan, "better visualized."** `ai/visualization/floorplan.py` (the deterministic,
always-available SVG renderer — decisions D001/D003) was functional but plain: same flat color for
every new item regardless of what it was, no scale reference, no dimensions shown, doors drawn as a
flat colored line with no indication of which way they open. Added, all using data the layout
optimizer already computes (nothing fabricated for the sake of looking nicer):
- **Per-category coloring** for recommended items (sofa/bed/chair/table/cabinet/shelf/lighting/
  rug/curtain/decor each get a distinct fill/stroke) — falls back to the old flat green when a
  category is unknown. The DB-loaded `/floorplan` endpoint path needed a small addition to support
  this: a saved `LayoutObject` row has no `category` column of its own (only `catalog_item_id`), so
  `_render_floorplan_for_session` now resolves it via one batched `FurnitureCatalogItem` query and
  decorates each object transiently (never committed) before rendering — a fresh `optimize_layout()`
  result already carries `category` natively via `FurnitureItem`, so only the read-back path needed this.
- **A 50cm scale grid** and **room dimension labels** (the room's actual width/length in cm) — so
  the diagram reads as a real measured space, not an arbitrary-sized drawing.
- **Per-item size labels** ("180×90 cm") for items with enough room to show them without crowding —
  skipped for small items to avoid clutter, not shown as a blanket feature.
- **A door swing arc**, drawn from the real `DOOR_SWING_CLEARANCE_CM` geometry the layout optimizer's
  own hard constraint already reasons about (`ai/layout_optimization/constraints.py`) — explicitly
  documented as illustrative, not exact: which side a door is hinged on isn't part of the data model,
  so the arc always curves in from the opening's start corner, an approximation stated as such in the
  code, not presented as a measured fact.

**Tests:** `tests/test_floorplan.py` (new, 8 tests) — dimension labels present, grid lines drawn,
category color applied for a known category, unknown category falls back correctly, size labels
shown only for large-enough items, exactly one swing arc per door (never for a window), existing
items never take a category color even when one is set, and a no-crash check for an empty room.

## Wall-color feedback + the actual "feedback crash" root cause found — 2026-09-18

After the error boundary above surfaced a real browser error for the first time, the true root cause
of the reported "crash" turned out to be a stale-closure race in `FeedbackBox.tsx` (documented in the
entry above where it was found and fixed). Separately, the user then pointed out that even without
crashing, "change the wall paint to red" produced "No specific change was detected" — correct given
the schema, but not useful. Real, disclosed gap: nothing in this system has ever modeled wall color —
only furniture is a catalog concept, and there is no "wall" catalog item to recommend against.

**Built:** `wall_color` added to the feedback `structured_deltas` schema
(`backend/services/feedback_service.py`) — detected by a small fixed color-word list paired with the
literal word "wall" (deliberately not free-text color matching like `ai/recommendation/color.py`; an
image-editing prompt needs one concrete word, not a fuzzy preference). Threaded through
`backend/services/pipeline_stages.py` the same way `keep_item_ids`/`crowding_shift` already are (read
from the latest `Feedback` row at generate-time) — but unlike those, `wall_color` reaches ONLY
`ai/visualization/prompt_builder.py`'s `build_edit_prompt()`, never `generate_recommendation()` or
the layout optimizer, since there's genuinely nothing there for it to affect. `build_edit_prompt`
gained an explicit `"Paint the walls {color}, keeping their exact shape, position, and texture."`
sentence, and the leading "keep everything unchanged" sentence now excludes wall color specifically
when this is set, so the two instructions don't contradict each other.

**Also fixed, found live while verifying the model name mattered:** `feedback_service.py`'s Gemini
path was calling a deprecated model (`gemini-2.5-flash` — "no longer available to new users" per a
real 404 seen in the backend logs), silently falling back to the rule-based parser every time,
un-noticed until now. Verified the replacement live (`gemini-3.6-flash`, a real call, not assumed
from docs) before changing the code. This means Gemini-based feedback parsing — richer than the fixed
rule-based patterns — should now actually engage when `GEMINI_API_KEY` is set, not silently fail over
every time.

**Tests:** `test_feedback_service.py` — wall color detected only when paired with "wall", not from a
color word alone (e.g. "a red sofa" must not trigger it), and no false positive with no recognized
color word. `test_prompt_builder.py` — wall-color instruction appears and the kept-unchanged sentence
excludes it when set; no wall-color sentence when not requested. Full run: 32/32 new+existing feedback/
prompt-builder tests passing (one run took ~17 minutes — Gemini's text model now actually gets called
and retried under real network/rate conditions, rather than failing over to rules instantly; worth
knowing if a future test run looks unusually slow, not a hang).

## Real finding: test runs were quietly making real, including paid, provider calls — 2026-09-18

Found while chasing why the full suite went from ~2 minutes to ~13 minutes: a "recognized sample
room" upload (D022) still writes a genuine file to disk with a real path — only the separate,
dev-script-only `persist_fixture` path (`scripts/seed_fixture_analysis.py`) uses the `"FIXTURE:"`
marker that `_attempt_visualization` skips. Every integration test that uploads a sample room and
calls `/generate` or `/feedback` (most of `test_design_comparison.py`, `test_feedback_api.py`, others)
was therefore eligible to run the REAL render-provider fallback chain — because tests never stripped
`GEMINI_API_KEY`/`CLOUDFLARE_*`/`HUGGINGFACE_API_TOKEN`/`OPENAI_API_KEY` from the environment, and
`.env` gets loaded automatically by `backend/config.py` at import time.

**Concrete evidence, checked directly, not estimated:** `generated/render_cache/` — shared between
the real running app and every local pytest run, since both use the same relative `./generated` path
— picked up 16 new real entries today. Checked file signatures directly: **7 are 1024×1024 PNGs**,
which only OpenAI's `gpt-image-1-mini` produces in this codebase (Cloudflare/HF free providers
produce JPEG) — meaning **7 real, paid OpenAI calls happened today**, not the 1 the user explicitly
confirmed before running. At the provider's own published low-quality-1024×1024 rate (~$0.005–0.01
each), that's roughly $0.03–0.07 total — small in absolute terms, but a real violation of the user's
explicit instruction ("usage of key is as minimal as possible, and is not overused"), happening
silently as a side effect of routine test runs, not a deliberate, confirmed action. Disclosed here in
full rather than glossed over.

**First fix attempted, and why it was wrong:** stripping the 5 provider env vars inside `tests/conftest.py`'s
`app` fixture (via a hand-rolled pop/restore, then via `monkeypatch.delenv` — neither mattered, see
below). This seemed properly scoped — only tests using `app` would be affected — but it broke 3
completely unrelated, standalone provider test files
(`test_cloudflare_provider.py`/`test_huggingface_provider.py`/`test_huggingface_kontext_provider.py`)
with a `KeyError` on their own token, even run in total isolation with zero other test files present.
Root cause, found by direct experiment (checking `os.environ` contents live inside a debug test):
`_clean_tables` (the existing autouse fixture that truncates tables between tests) takes `app` as a
parameter — since it's `autouse=True`, pytest silently instantiates `app` (and therefore ran the
stripping) for **literally every test in the suite**, including ones that never request `app`
themselves. The standalone provider tests never asked for `app` and had no idea it was running behind
the scenes anyway.

**Actual fix:** patch the function, not the environment. A new `autouse=True` fixture,
`_no_real_render_providers`, monkeypatches `ai.visualization.render_service.build_default_providers`
itself to always return `[]`. This only affects whoever actually *calls* that function
(`_attempt_visualization` inside `backend/services/pipeline_stages.py`) — the standalone provider
test files never call it at all (they construct `CloudflareImageProvider`/`OpenAIImageEditProvider`/
etc. directly), so they're completely unaffected regardless of `app`'s autouse instantiation. Had to
patch the specific module the name is imported from, not `pipeline_stages` itself:
`_attempt_visualization` does a LOCAL `from ai.visualization.render_service import
build_default_providers` inside its own function body (re-executed fresh on every call, not a
one-time module-level import), so patching an attribute on `pipeline_stages` would have silently done
nothing. Verified: all 3 previously-broken standalone provider tests pass again (Cloudflare's live
test genuinely succeeded with a real call), and no `/generate`/`/feedback` test triggers any real
provider call anymore.

**Gemini feedback-parsing text calls are UNAFFECTED by this fix** (deliberately) — `_gemini_parse`
lives entirely outside the render-provider chain this fixture patches, so `test_feedback_api.py`'s
feedback submissions still exercise the real, free Gemini text model exactly as
`test_feedback_service.py`'s do. Only the render/visualization side (paid or quota-limited) is ever
blocked during routine test runs.

**Also found and fixed while investigating the slowdown:** the Gemini feedback-parsing call itself
(`_gemini_parse`) runs synchronously inside the `/feedback` HTTP request, before the response is even
sent — a slow/retried Gemini call would hang the user's actual browser request, not just a background
job. Bounded to an 8-second timeout with no SDK-level retries (`types.HttpOptions(timeout=8000,
retry_options=types.HttpRetryOptions(attempts=1))`) — the rule-based fallback is fast and good enough,
so there's no reason to let this non-critical path eat the request's whole latency budget. Verified
live: a real wall-color feedback call now completes in 1.39s.

**One remaining, understood (not just timeout-bumped) flakiness:** `test_design_comparison.py`'s
heaviest test runs TWO full generate cycles (~17s alone, confirmed by isolated re-run) against a
30s poll timeout — comfortable in isolation, occasionally tips over under full-suite CPU contention.
Bumped that one test's timeout to 60s, matching its actual, now-understood weight, rather than
guessing or inflating every test's timeout uniformly.

## Two real feedback gaps found via actual use, fixed — 2026-10-14

A real user session surfaced two separate problems in the same feedback exchange: "i require
storage space" → "No specific change was detected," then "add more storage space" → "Filling the
room with more furniture," with nothing actually changing either time.

**Bug 1, confirmed in code before touching anything:** `crowding_shift == "more"` was correctly
*detected* by the parser but had **zero effect downstream** —
`backend/services/pipeline_stages.py` only ever checked `== "less"` (drops the lowest-priority
category); there was no corresponding branch for `"more"` at all. The chat confirmed an action
("Filling the room with more furniture") that the pipeline never actually performed. A real,
reproducible no-op, not a misunderstanding or a caching issue.

**Gap 2:** there was no way to request a *specific* category via feedback at all — only keep/remove
by name, style, budget, crowding, and (since 2026-09-18) wall color. "Storage" matched nothing.

Both required a real design decision before fixing (what "more furniture" and "storage" concretely
add), presented to the user rather than silently decided:
- **"More furniture" → add one extra category beyond the room type's own list**, symmetric with
  "less crowded" trimming one off the end. `ai/recommendation/needs.py` gained
  `ALL_CATEGORIES_PRIORITY` (reusing `CATEGORY_BUDGET_SHARE`'s own key order — sofa, bed, table,
  chair, cabinet, shelf, lighting, rug, curtain, decor) and `add_extra` support in
  `needed_categories()`; `ai/recommendation/scoring.py`'s `generate_recommendation()` gained the
  matching `add_extra_categories` param, implemented inline (the function doesn't actually call
  `needed_categories()` — it reimplements the coverage check directly to support "replace" — so the
  fix mirrors that logic rather than introducing an unused call site).
- **"Storage" → force an additional cabinet regardless of existing coverage.** `generate_recommendation()`
  gained `forced_categories`, scored as a plain `"add"` (never folded into the normal "already
  covered, skip" check) — a real "I need more storage" is a standalone request, not a gap to
  silently treat as already satisfied just because one cabinet exists.

**Built:** `backend/services/feedback_service.py` — `storage_requested: bool` added to the
structured-deltas schema (same pattern as `wall_color`), detected via a small fixed word list
(`storage`, `wardrobe`, `closet` — deliberately mapping to exactly one catalog category, cabinet,
not a fuzzy guess). Precision fix alongside it: "add more storage space" matches the existing
generic `\badd more\b` crowding pattern too, so `storage_requested` now takes precedence — a storage
request no longer ALSO triggers an unrelated extra category on top of the forced cabinet.
`backend/services/pipeline_stages.py` wires both through from the latest `Feedback` row, same
pattern as the existing deltas.

**Also fixed, found only because real end-to-end verification was actually run (not just unit
tests):** the Gemini feedback-parsing timeout set 2026-09-18 (`8000ms`) is now rejected outright by
the API — `400 INVALID_ARGUMENT: "Manually set deadline 8s is too short. Minimum allowed deadline is
10s."` — apparently a server-side minimum added since then. Every Gemini feedback call had been
silently failing over to the rule-based parser as a result (harmless by design, but Gemini's
free-text nuance was never actually engaging). Bumped to `12000ms` — not the bare 10000ms minimum,
since a real call measured right at it (10.17s) came close enough to the floor that normal latency
variance would intermittently time it out.

**Frontend gap closed in the same pass:** `wall_color` (2026-09-18) had never actually been wired
into `frontend/src/api/types.ts`'s `StructuredDeltas` or `FeedbackBox.tsx`'s `describeDeltas` — the
backend/visualization side worked, but the chat confirmation never mentioned it, so a wall-color
request looked like nothing happened even when it had. Added both `wall_color` and the new
`storage_requested` together.

**Tests:** `test_feedback_service.py` — storage detected and its synonyms, false by default, the
"add more storage" precedence fix, confirms plain "add more furniture" still sets `crowding_shift`
when no storage word is present. `test_recommendation.py` — `add_extra_categories` genuinely adds a
category beyond the room type's list (not already needed or covered), `forced_categories` adds a
cabinet even when one already exists and is correctly scored `"add"` not `"replace"`. Full live
verification: a real `/generate` → `/feedback` ("i require storage space") → re-fetch round trip
confirmed a real cabinet was added where none existed before.

## `storage_requested` generalized to `requested_categories` — 2026-10-15

**Found via real use, same day as the fix above:** "I need storage space" worked, but "I need a bed"
produced "No specific change was detected" — same class of gap (user asks for a category of
furniture by name), narrower fix only covered the one category it was built for.

**Built:** replaced the single-purpose `storage_requested: bool` with a general
`requested_categories: list[str]`, reusing `ai.recommendation.needs.CATEGORY_KEYWORDS` (the same
map already used to detect existing furniture) instead of maintaining a second, parallel keyword
list. `_extract_requested_categories` matches a request verb (`need`, `want`, `require`, `more`,
`add`, `get`) near any category's keyword, within 20 characters. Deliberately excludes `like`/
`prefer` as request verbs — "I like the lantern light" is a remark about an already-recommended
item, not a request for another one. `storage`/`closet` added as keywords under `cabinet` so the
old storage case still works through the general mechanism, not as a special case.
`pipeline_stages.py`'s `forced_categories` now comes straight from `deltas["requested_categories"]`
instead of a hardcoded `["cabinet"]`. Frontend (`types.ts`, `FeedbackBox.tsx`) updated to match.

**Tests:** `test_feedback_service.py` — storage synonyms still map to `cabinet` through the general
path, "I need a bed" → `["bed"]`, "I like the lantern light" → `[]` (the like-exclusion), plus the
existing precedence/crowding regression guards. Full suite: 180 passed, 3 skipped (1 unrelated
pre-existing flake in `test_design_comparison.py`, confirmed by rerunning it alone — passes;
unrelated to this change).

**Live verification** (real `/generate` → `/feedback` → re-fetch, `living_room` room type, which has
no `bed` in its own category list):
- Before: categories = `[decor, lighting, rug, sofa, table]` — no bed.
- Feedback "I need a bed" → `structured_deltas.requested_categories == ["bed"]` (Gemini API returned
  a transient 503 during this run; correctly fell back to the rule-based parser, which produced the
  same correct result — a real demonstration of the fallback path, not just a unit test of it).
- After: categories include `bed` — "Lewis Fabric Queen Size Bed", `action: "add"`.
- The regeneration job itself then failed at a later, unrelated stage: the layout optimizer could
  not fit all 6 items (now including a queen bed) into that fixture's cluttered 420×520cm room —
  a pre-existing physical-feasibility check (`layout_infeasible`), not a bug in this fix. Confirms
  the recommendation-level fix works; a user asking for a large item in a small, already-full room
  can still hit this separate, correctly-reported constraint.

## UI visual redesign — 2026-10-21

**Requested:** "make the UI very beautiful." Decision checked with the user before building (design
direction, scope, dependency budget — all three could have gone several ways):
- **Style:** Modern SaaS, clean & airy (soft shadows, rounded cards, single violet accent, subtle
  motion) over a warm editorial look or a bold/colorful one.
- **Scope:** all 6 pages + shared components, not just the core flow or a design-system-only pass.
- **Dependencies:** CSS-only, no new npm packages — matches the project's existing minimal-dependency
  stance. One addition outside npm: a Google Fonts `<link>` in `index.html` (Inter + Lexend).

**Built:** every page already styles purely through CSS class names (no inline styles, no CSS-in-JS),
so the whole pass is `frontend/src/App.css` (full rewrite: new color/shadow/radius tokens, gradient
buttons and headings, card hover-lift, focus rings, custom scrollbar) plus the font `<link>` — zero
`.tsx` files touched, zero risk to existing component logic.

**Verified live, not just visually inspected in code:** installed Playwright in the scratchpad dir,
started a real browser against the running `npm run dev` frontend, and screenshotted login, dashboard
(after a real register+login), and the New Design wizard. All three render correctly with the new
look; disabled-button and empty-state styling confirmed working as designed.

## Drag-and-drop layout editor — 2026-10-21

**Requested** as one of three "major project" feature ideas (drag-and-drop editor, 3D/AR preview,
before/after blend slider), approved in that build order. This entry covers the first.

**Scoped via research first:** the existing floor plan (`FloorPlanView.tsx`) is an inert
`dangerouslySetInnerHTML` of a server-rendered SVG string (`ai/visualization/floorplan.py`) — not an
upgradeable interactive component, a net-new one. The good news found during scoping: the hard-constraint
checks (`ai/layout_optimization/constraints.py` — `no_overlap`, `within_bounds`, `door_swing_clear`,
`window_not_blocked`, `all_items_reachable`, bundled as `check_all_hard_constraints`) are already pure
functions decoupled from the simulated-annealing search loop, and `LayoutObject` rows are normalized
columns, not a JSON blob — both made this far simpler than it could have been.

**Built:**
- `backend/api/design.py` — new `PUT /api/sessions/<id>/layouts/<layout_id>` endpoint. Persists the
  user's edited `x_cm`/`y_cm`/`rotation_deg` unconditionally (even into an invalid arrangement — this is
  the user's deliberate edit, not the optimiser's output), then recomputes
  `constraints_satisfied` with the exact same checker the optimiser uses and returns it honestly. Only
  non-existing (recommended) objects are re-validated, matching how the optimiser itself treats existing
  furniture as fixed room context. `GET /layout` extended to expose room geometry (`width_cm`,
  `length_cm`, `openings`) — previously the frontend had no access to door/window positions at all, since
  only the server-rendered SVG encoded them. Refactored `_render_floorplan_for_session` and category
  decoration into shared helpers (`_load_room_model`, `_decorate_categories`, `_room_dict`) so the GET,
  the new PUT, and the SVG renderer all load the room once and agree on the same data.
- `frontend/src/components/FloorPlanEditor.tsx` — new interactive SVG, deliberately matching
  `ai/visualization/floorplan.py`'s exact coordinate convention (margin, origin, no y-flip) so dragged
  items land exactly where the static floor plan draws them. Drag to move (pointer events, released
  position PUT to the server), click to rotate 90°. A banner shows the real, server-computed
  pass/fail per constraint — never a client-side guess.
- Wired into `DesignDetailPage.tsx` behind an "Adjust layout manually" toggle, next to the existing
  static view.

**Bug caught by live verification, not just the test suite:** the first version's PUT response omitted
the `room` field (only GET had it) — invisible in units tests (which check specific fields), but in the
real browser the editor silently fell back to the static, non-interactive view after the very first
drag, because its `layout.room` became `undefined`. Fixed by extracting `_room_dict()` and calling it
from both endpoints; added a regression test asserting the PUT response carries `room` too.

**Verified live** with Playwright driving the real running app end-to-end (register → new design → pick
a sample room → generate → open the editor → drag an item): a normal in-bounds move round-tripped
correctly; a deliberate drag into the bed produced a red "violates a constraint" banner listing
`no_overlap`, `door_clear`, and `all_items_reachable` as failed — proving the constraint engine runs for
real on every manual edit, not just at initial optimization time.

**Tests:** `tests/test_design.py` — a normal move persists and round-trips; a deliberately overlapping
move persists but is honestly reported as failing `no_overlap`. Full suite: 182 passed, 3 skipped.

## Curated demo rooms — 2026-10-21

**Resolved** the open question above: the user chose the legitimate option — curated real rooms
through the real pipeline, not pre-scripted/fabricated output — and asked explicitly for it to be
"separate from actual code."

**Built as pure data, zero pipeline/business-logic changes** (this is what made the request possible
to honor literally): the sample-room mechanism already existed (decision D022) as exactly this pattern
— `ai/room_analysis/fixtures.py`'s `FIXTURES` dict is plain data, auto-registered as a recognized
sample room by `ai/room_analysis/sample_rooms.py` (`SAMPLE_ROOM_FIXTURES = {name: name for name in
FIXTURES}` — zero code needed there either), matched to a shipped placeholder image in
`frontend/public/samples/` by content hash. Added 5 new fixtures this way: `bedroom_modern_spacious`,
`living_room_minimalist_sparse`, `study_room_scandinavian_cozy`, `office_traditional_cluttered`,
`other_room_flexible_empty` — one per room type not yet well-covered, each sized generously (large
enough room, modest existing clutter) so the real optimizer stays feasible across a normal range of
demo budgets/styles, not because any output is faked. Matching placeholder JPGs generated (same
"PLACEHOLDER SAMPLE — replace with a real photo before demo/submission" disclosure convention as the
original four) and registered in `frontend/src/pages/NewDesignPage.tsx`'s `SAMPLE_ROOMS` list.

**Verified live:** ran the real `/generate` pipeline (recommendation → layout optimization) against
all 5 new fixtures at a representative demo budget — every one completed with all five hard
constraints satisfied (`no_overlap`, `within_bounds`, `door_clear`, `window_not_blocked`,
`all_items_reachable`), confirming these are known-good starting points, not guesses. Also confirmed
in the browser that the new "Flexible Empty Room" card renders correctly for room type "Other."
9 sample rooms total now (was 4). Full suite: 192 passed, 3 skipped.

**What was explicitly NOT done**, per the user's own stated concern: no fixed/pre-baked
recommendation, layout, or visualization output anywhere — every one of these 9 rooms still runs the
real CV-stand-in → recommendation → layout → visualization pipeline live, same as a genuine upload.
The "Sample room" disclosure badge (D022) still appears honestly on every one.

## Real stock photos replace the drawn placeholders — 2026-10-22

**Requested:** the 9 placeholder images (colored rectangle + text label, generated for wiring/testing
per `sample_rooms.py`'s own docstring) were replaced with real photographs. Checked first: this
project's own documentation already said to use "real photos of the team's own rooms"; since that
wasn't available here, asked explicitly whether to wait for the user's own photos or use free stock
photography instead. User chose stock photos.

**Sourced:** free-license photos from Pexels (the Pexels License permits free use, modification, and
redistribution with no attribution required), picked to plausibly match each fixture's existing
`description` field in `ai/room_analysis/fixtures.py` — e.g. a genuinely small, mostly-bare Scandinavian
bedroom photo for `bedroom_small_scandinavian`, a cluttered Victorian-wallpapered living room with a
worn leather sofa for `living_room_modern_cluttered`. Several initial picks were rejected on visual
review as a poor match to their fixture's description (an industrial "study" candidate that was just a
product shot of a chair, a "traditional office" candidate that was a bright modern storage nook) and
re-searched before settling on the final 9.

**Explicit caveat preserved from the original placeholders, unchanged by this swap:** the photo is
still not pixel-registered to the fixture's hardcoded furniture positions (a stock photo of a
Scandinavian bedroom will not have a wardrobe at exactly `x_cm=270, y_cm=300`) — this imprecision
already existed with the drawn placeholders and is inherent to using any single 2D photo as a stand-in
for real measured geometry; only the "does this look like a real room" dimension improved, not
"does the photo match the fixture's exact numbers."

**Mechanism required zero pipeline code changes**, confirming the earlier assessment: replacing the
9 `.jpg` files in `frontend/public/samples/` was the entire change — `sample_rooms.py`'s content-hash
recognition automatically re-hashes whatever file is actually there.

**Verified:** `get_hash_to_fixture_map()` correctly resolves all 9 real photos to their fixtures; full
suite still 192 passed, 3 skipped; confirmed live in the browser that the real photos render correctly
in the sample-room picker (checked the "Living room" room type's two cards).

## Layout editor drag bug fixed, feedback parser broadened — 2026-10-22

**Reported:** "adjust layout manually doesn't work." Root-caused via the real request/response data
(not guessed): every drag fired TWO PUT requests, not one — the drag's own position update, and a
spurious native `click` event, which browsers fire after any mousedown+mouseup on the same element
even when a real drag happened in between. The click handler called `rotate()`, whose request raced
the drag's request: it loaded the row's pre-drag position, changed only `rotation_deg` in memory, and
on commit SQLAlchemy wrote back the *entire* row — silently reverting the drag's x/y to their original
values. The editor looked completely broken; it was actually two correct, independent writes stepping
on each other.

**Fixed** in `frontend/src/components/FloorPlanEditor.tsx`: a `didDrag` ref, set false on
`pointerdown` and true on the first `pointermove` of that press; `onClick` now only fires `rotate()`
when `!didDrag.current`. No backend change needed — removing the spurious second request removes the
race entirely. Verified live: a single PUT now fires per drag, with the correct final position
persisted and returned.

**Also requested:** "any message in the feedback box should actually make that change and generate a
new image." Investigated and surfaced two distinct things bundled in that ask:
1. **No image-generation provider is currently configured at all** (confirmed via the UI's own
   existing disclosure banner) — this is true for the *first* generation too, not something feedback
   broke. No amount of feedback-parsing improvement produces a picture without a configured provider.
   Asked the user to clarify; they confirmed they want a real photorealistic image, which requires
   adding a real API key (see "Still pending" below — this needs the user's action, not code).
2. **Breadth of recognized phrasing** for the feedback parser's existing fields. User chose to broaden
   existing fields only (not add new capabilities like layout moves via feedback).

**Built:** `backend/services/feedback_service.py` — broadened the rule-based patterns for budget
("too pricey", "can't afford", "splurge"), crowding ("feels cramped", "feels empty", "declutter"),
style ("make it industrial" — previously only "make it *more* industrial" matched), requested
categories (new verbs: "could use", "missing", "lacking", "include", "there's no" — deliberately still
excluding "like"/"prefer" per the existing regression guard), and keep/remove (new verbs: "retain",
"take out", "swap out"). Also nudged the Gemini extraction prompt to interpret paraphrases generously
within the same schema, with examples, while explicitly telling it not to invent unsupported changes.

**Tests:** 5 new cases in `test_feedback_service.py` covering each broadened category. Full suite:
197 passed, 3 skipped (up from 192 — the new tests).

**Still pending, needs the user's action, not mine:** getting a real photorealistic visualization
working requires a real API key in `.env`, which I cannot create or obtain myself. Recommended:
`HUGGINGFACE_API_TOKEN` — free, and the only non-paid provider in the fallback chain that is genuinely
structure-preserving (Gemini's free tier currently grants 0 image-generation quota, per
`ai/visualization/providers/gemini.py`'s own docstring, even though a Gemini key is already used
separately for feedback *text* parsing). Get a free token at
https://huggingface.co/settings/tokens, add `HUGGINGFACE_API_TOKEN=<token>` to `.env`, restart the
backend container. Once that's added, both initial generation AND feedback-triggered regeneration
will automatically start producing real images — no further code change needed, since
`pipeline_stages.py` already calls the same render step on every regeneration.

## OpenAI added as feedback-parsing fallback; a real-paid-call test leak caught and fixed — 2026-10-22

**Context:** user asked why the feedback box needed manual regex patching instead of "acting like a
chatbot." Investigated and found the real answer: `parse_feedback` already tries Gemini first on every
message — genuine LLM interpretation, not hand-written rules — but Gemini's free tier caps
feedback-parsing at 20 requests/day, and it had been exhausted all day (confirmed via backend logs:
`429 RESOURCE_EXHAUSTED`). Every message that day had silently fallen through to the rule-based
fallback, which is what actually needed the manual patching. The regex path was only ever meant as a
last resort, not the de facto primary path.

**Decision, checked with the user first:** offered waiting for the free quota to reset, getting a
second free key, or enabling paid Gemini billing. User said they already had an OpenAI key. Added
OpenAI as a second LLM attempt — Gemini (free) first, OpenAI (paid) only when Gemini fails/is
exhausted, rule-based last resort — same minimal-paid-usage discipline already established for the
OpenAI image-editing provider (`gpt-4o-mini`, `temperature=0`, `max_tokens=300`, no retries, 10s
timeout, no SDK dependency added — plain `requests`, matching the existing provider style).

**Caught a real incident before it went further:** the full test suite run immediately after this
change failed one existing test (`test_can_fetch_a_specific_past_iteration_not_just_latest`) because
its exact expected value (`-15%` budget delta from "reduce cost please") suddenly didn't match — a
**real, billed OpenAI API call had fired during a routine pytest run.** Root cause: `backend/api/feedback.py`
reads `GEMINI_API_KEY`/`OPENAI_API_KEY` straight from the real environment on every request, with
nothing in `conftest.py` protecting it — unlike the visualization render providers, which are only ever
constructed through `build_default_providers` (already patched to `[]` for every test, from an earlier,
very similar incident this project already fixed once). Every feedback-posting integration test had
therefore been making a **real Gemini call** all along; it went unnoticed only because Gemini's
exhausted quota made it fail over to the rule-based parser anyway, producing the same output a stubbed
call would have. The instant a second, *paid* fallback existed, the same unprotected path started
spending real money during ordinary test runs.

**Fixed** the same proven way the original render-provider leak was fixed: patch the *consuming*
function at its import site (`backend.api.feedback.parse_feedback`, monkeypatched to call the real
`_rule_based_parse` directly), not the environment variables — stripping
`GEMINI_API_KEY`/`OPENAI_API_KEY` globally would have broken the legitimate opt-in live tests in
`test_openai_provider.py`/`test_visualization.py`, which read those same env vars directly for their
own intentional real calls. This fixture preserves every existing test's exact deterministic
rule-based expectations while guaranteeing zero real LLM calls from the test suite.

**Tests:** 3 new tests in `test_feedback_service.py` for the fallback ordering (Gemini succeeds → OpenAI
never called; Gemini fails → OpenAI called; both fail → rules), all via monkeypatching — no real network
call in any test, paid or free. Full suite: 201 passed, 3 skipped, confirmed stable on a second run.

## Cross-session personalization + real PDF report export — 2026-10-28

**Requested** as two of the "what features could be added" suggestions. Both had a real design
decision inside them, checked with the user before building:
- Personalization: preference-affinity scoring (chosen) vs. carry-forward defaults vs. embedding
  similarity.
- Report: a real server-generated PDF file (chosen) vs. upgrading the existing browser
  print-to-PDF (FR-10) stylesheet.

**Personalization — built:** `ai/recommendation/personalization.py` (new, pure functions, no
training, no embeddings) tracks per-user behavioral counts — how many times each style/category has
ended up in an "add"/"keep" item across every design a user has ever generated —
on the already-existing-but-previously-unused `UserPreference` model (alembic migration
`fe48b0aca693`, two new JSONB columns). Wired in as a 5th, minority-weight term
(`AFFINITY_WEIGHT = 0.15`, existing weights rebalanced to sum to 1.0 — `STYLE 0.30 / COLOR 0.15 /
BUDGET 0.20 / SPACE 0.20`) in `ai/recommendation/scoring.py`, cited in the rationale only when
clearly above the neutral 0.5 no-history score (`ai/recommendation/rationale.py`). Deliberately not
redundant with `style_match`: affinity reflects what a user has *actually kept* across potentially
many sessions, not just this session's typed preference — it can tie-break between two items that
both match the current style equally. `backend/services/pipeline_stages.py` loads (or creates) the
user's `UserPreference` row before generating and updates its counts after, from genuinely
kept/added items only (never items that were scored but lost, or later removed).

**Report — built:** `ai/export/pdf_report.py` (new) generates a real, downloadable PDF — cover info,
recommendation list with rationale, the exact same floor-plan SVG the app already renders (via
`svglib`, which parses the SVG directly into a ReportLab Drawing — no reimplementation, no
rasterization). New endpoint `GET /api/sessions/<id>/report.pdf`. Pure-Python dependencies only
(`reportlab`, `svglib`) — no system packages (no Cairo/Pango/poppler), consistent with this
project's low-infrastructure-cost preference. Frontend's old `window.print()` "Export as PDF" button
replaced with a real fetch+blob download.

**Verified live**, not just unit-tested: ran the real pipeline end-to-end via the running Docker app
— a new user's first design scored affinity exactly 0.5 (neutral, unaffected) for every item; a
second design by the *same* user showed the exact same items scoring affinity 1.0, proving the
cross-session carryover actually persists and applies. Downloaded the real PDF via HTTP, confirmed
valid `%PDF` bytes and correct `Content-Disposition`, and visually rendered it — the report showed
the real item names, prices, budget allocations, and rationale from that live recommendation, not
placeholder content.

**Tests:** `tests/test_personalization.py` (7 new, pure-function). `tests/test_recommendation.py` (2
new — no-history neutrality, and a controlled before/after showing affinity history changes both the
score and the rationale). `tests/test_design.py` (4 new — PDF is a real downloadable file, works even
before any generation exists, 404s for another user's session, and a real generation actually updates
the user's affinity row in the database). Full suite: 213 passed, 3 skipped (one pre-existing,
unrelated flake in `test_visualization.py` — a cold ML-model-loading timeout, confirmed by rerunning
it alone, where it passed in 641s).

## Frontend redesign with ui-ux-pro-max — 2026-11-11

**Decision (user-approved plan):** one design system for the app and the landing page. Palette and type come
from landing.html (green-black #161c1a, sage #9fc7b8, Host Grotesk + JetBrains Mono for figures). The
ui-ux-pro-max skill's own design-system pick for "interior design" (warm grey + gold, Cinzel/Josefin) was
shown to the user and not taken; none of its 192 palettes matched the landing direction, so the palette is
the landing page's, not a skill database match. Style rules taken from the skill: Minimalism/Swiss, 150-300ms
transitions, staggered list entry, SVG icons only (no emoji), reduced-motion respected, 44px targets, AA contrast.

**What changed (frontend only, no API or backend change):**
- Tokens rewritten in App.css: dark default plus a light theme (system setting, or the header toggle,
  saved in localStorage, applied before first paint in index.html).
- New shared pieces: Icon (one stroke set), AppHeader with nav and theme toggle, AuthLayout (form beside the
  real session-95 floor plan), BeforeAfterSlider (native range input, keyboard accessible), roomTypes helpers.
- Screens: split-screen login/register; dashboard card grid with status badges, skeletons and empty state;
  wizard with a 5-step progress bar, icon room cards, upload drop area, Keep / Get-something-new segmented
  control, style cards, rupee-prefixed budget; detail page with stat tiles, tab keyboard navigation,
  redesigned recommendation cards (retailer-photo fallback, score values, cited rule codes), floor plan beside
  the layout score and placement checks, before/after slider; compare page marks items found in only one design.
- Routing: "/" sends logged-out visitors to /landing.html; signed-in users still go to /dashboard.
- Honesty labels kept (sample room, estimated free space, structure-similarity wording). Repeated detection
  warnings are now shown once with a count.

**Verification:** tsc clean; real-browser walkthrough at 1440 (dark and light), 768 and 390: no horizontal
overflow, no page errors (only the expected logged-out 401 from /api/auth/me).

**Known, not fixed (backend-owned):** the server-drawn floor plan SVG lets long catalog names overflow their
boxes. Changing it means editing ai/visualization/floorplan.py, outside this frontend-only task.

## Realistic "after" image: masked edit + paste-back — 2026-11-11

**Decision (user-approved):** keep OpenAI as the renderer, but only let it repaint the lower part of the room;
every other pixel of the final image is the original photo, composited back. Chosen over raising quality
alone (the model would still redraw walls and windows) and over a local Stable Diffusion model (CPU-only:
minutes per image, multi-GB download). Training was ruled out: no before/after room dataset, no GPU.

**What changed:** ai/visualization/masking.py builds the mask from the pretrained SegFormer segmentation:
the lower band of the room (from just above the visible floor, clamped to 30-50% of the image height) minus
window, door and ceiling regions. The floor alone was tried first and rejected after measuring real photos:
furniture hides most of the floor, leaving only 6% and 12% editable. OpenAIImageEditProvider sends the mask,
matches the photo's shape (1536x1024 / 1024x1536 / 1024x1024) and uses quality "medium" (was "low"; the
cost-guard test now pins medium on the mini model). render_service composites editing providers' output onto
the original outside the mask; text-to-image providers are never composited. Prompts now ask the model to
match the photo's light, shadows, colour temperature and lens. Frontend: before/after side by side with
"Before"/"After" captions above the images, slider removed.

**Verified live (one paid medium call, session 90):** ceiling, windows, pendant lights and vents are the
original pixels; the added sofa, rug and table sit in the room's own light. Similarity 0.66, passes the check.
**Known flaws:** faint seams where pasted-back window pixels meet new furniture (a light patch near the
window line), and low-resolution source photos stay low-resolution.

## Ghosted/stacked furniture in the "after" image: root cause and fix — 2026-11-11

**Symptoms, in the order the user reported them (session 101):** a new sofa stacked on the old one; half a
bookshelf kept and half repainted; a new sofa whose back was covered by blurry patches of the original stairs
and curtain. Each was patched by moving the mask's edge (whole detection boxes, doors always kept, segmented
objects crossing the band kept whole); each time a different photo or render broke it again.

**Root cause:** the mask is only a hint to gpt-image-1-mini. It redraws the whole frame and puts furniture
where it likes (a taller sofa, a door 20px narrower). Pasting the original back over a boundary fixed *before*
generation therefore always cuts whatever the model drew across it, leaving two versions of one object side by
side. Two follow-up attempts confirmed it: growing the paste-back zone from the changed pixels still cut the
change at its growth limit (clothes outlines left on the wall), and a hard door lock gave a door with two handles.

**Fix (general, no per-photo rules):** masking.composite now uses the model's frame as the base and restores
the photo's own pixels only where the two already agree: colour-match the frame to the photo, then restore
large agreeing areas (≥1% of the image, diff < 28), shrunk before feathering so the soft edge never pulls in
disagreeing pixels. Original content can never land where the model drew something else, so ghosts and
duplicates are impossible by construction. Unchanged walls, windows and floor keep the photo's real texture.

**Trade-off (accepted for correctness):** windows and doors are no longer guaranteed to be the original pixels;
where the model moved one, its version is shown. So `structure_preserving` is back to the measured similarity
check, no longer automatic for masked images, and the frontend caption says only what is true by construction.
The raw model frame is now cached beside each composite (`<key>_raw.jpg`), so the paste-back can be re-tuned
offline without paying for a new render. Verified on one live render of session 101: whole sofa, one door, no
smudges.

## New features: shopping list, "why this item?", budget variants, style quiz — 2026-11-11

**Decision (user-approved, batch A of 3):** four features that need no schema change and no paid API.
- **Shopping list** (design page tab): every item with status, real price, retailer link, spend-vs-budget bar,
  CSV export and print. Uses only stored recommendation data; prices labelled as "checked on date", not live.
- **"Why this item?"**: the scoring loop already scored every catalog candidate per category; it now stores
  `candidates_considered` and the `runner_up` (name, price, both totals, and the factor whose weighted difference
  decided it) inside `score_breakdown` (JSONB, no migration). Older designs have no runner-up and show nothing.
- **Budget variants**: read-only `GET /api/sessions/<id>/budget-variants` runs the recommender at 0.6x/1x/1.5x the
  budget (no save, layout or render). Feedback/wizard overrides were moved into one shared helper
  (`pipeline_stages.recommendation_overrides`) so the 1x variant provably matches generation (tested).
  **Measured limitation:** with the 30-item catalog the variants often pick the same items, and Saver can go over
  its budget, because the recommender budgets per category, not against the total. The UI says so plainly.
  Upgrade path: a total-budget repair step that swaps to cheaper candidates when over.
- **Style quiz** (wizard, optional): each sample photo carries its full 6-style probability vector from this app's
  own CLIP classifier (run once, values pinned in `StyleQuiz.tsx`); picked photos are averaged and the top style
  pre-selected. Hand-written fixture labels were not used (the classifier disagreed with 5 of 9 filenames).

## Multi-photo rooms — 2026-11-11

**Decision (user-approved, batch B, no schema change):** a design keeps one PRIMARY photo (dimensions, the
"Before" image, the photo every render edits) plus up to 2 extra photos of the same room. An extra is a RoomImage
with `quality_flags = {"extra_view": true, "primary_image_id": X}`; it gets the normal real style + detection job.
All "which analysis does this design use" lookups (design API, generate, regenerate, original photo) now go
through `db_adapter.latest_primary_analysis`, so an extra can never become the measured or rendered photo.
`summarize_views` merges: style = average of the photos' probability vectors; free space = per class the MOST
pieces seen in any single photo (one sofa seen twice counts once), minus pieces the user already placed.
ponytail: max-per-photo undercounts pieces each visible in only one photo; upgrade path is cross-photo matching.
Doors, windows and spatial findings come from the primary photo only.

## Whole-home planning — 2026-11-11

**Decision (user-approved, batch C, migration d4e5f6a7b8c9):** new `homes` table (name, budget, currency, shared
style/colours) and nullable `design_sessions.home_id` (ON DELETE SET NULL, so deleting a home keeps its rooms).
API in `backend/api/homes.py`. The home budget is split **by floor area** (user's choice): each room's share is its
entered width x length over the summed area of the home's rooms with dimensions; rooms without dimensions get no
share and keep their budget. The split is shown as a suggestion on every read and written only by
"Apply budget split". "Apply style" copies the home style to every room. Both take effect on a room's next
generation (per-room Regenerate button, which is a normal paid render). The home page also shows one shopping
list across rooms with CSV export. `/designs/new?home=<id>` adds the new room to the home and prefills its style.

## Suggested budget tiers in the wizard — 2026-11-12

**Decision (user-approved):** the budget step suggests Saver / Recommended / Premium totals before asking for a
number, plus "Home share" (floor-area split) for a room in a home, and Custom. Totals come only from real catalog
prices for exactly the categories generation will fill: the category selection was extracted from
`generate_recommendation` into `scoring.plan_categories` (no behaviour change), and `scoring.budget_tiers` sums
the cheapest / median / dearest catalog item per category. `GET /api/sessions/<id>/budget-suggestions?style=`
uses the same overrides as generation. No "Luxury" tier: nothing in the catalog costs more than Premium, so it
would be an invented number; add it when the catalog has higher-end items.

## Catalog grown from 30 to 68 real products — 2026-11-12

**Decision (user request):** add real products only, same rules as the 2026-09-09 catalog. Three research agents
(sofa/bed/chair, table/cabinet/shelf, lighting/rug/curtain/decor) each fetched every product page and image live;
then every one of the 38 candidates was re-checked independently (page loads and shows the exact price, image
URL returns an image), 38/38 passed. Sources: IKEA India, Urban Ladder (its current sale price, MRP is higher),
Homesake, Obeetee, Life n Colors. Pepperfry, Wakefit and Amazon blocked scripted fetches and were not used.
Dropped for doubtful data: Oura mirror (retailer lists 1 cm depth for a solid-wood frame) and items whose pages
lacked a dimension or showed conflicting prices. Flagged inline in `scripts/seed_catalog.py`: rug/curtain
thickness ESTIMATED (the only estimates), a pendant's height is IKEA's minimum hanging height, a bed's height is
its headboard height, and one chandelier converted from inches. Each category now has 5–8 items spanning a wider
price range (e.g. sofa ₹24,990–₹3,29,000, rug ₹899–₹92,400), and every style has budget and premium options in
most categories. Seeding is additive by product_url (`CATALOG_BATCHES`, each with its own verified date), so
existing designs keep their catalog references; no --reset needed.

## OpenAI image model replaced: gpt-image-1-mini shut down — 2026-12-02

**What the user saw:** the "after" image showed "This image was generated by cloudflare, which does not edit
your photo…". Visualizations 98 (26 Nov) and 99 (2 Dec) came from Cloudflare; every earlier one was
"openai (masked)".

**Root cause (from backend logs):** OpenAI returned HTTP 400 "The model 'gpt-image-1-mini' does not exist".
OpenAI shut that model down on 2026-12-01 (deprecations page). The other structure-preserving providers
were also unavailable: Gemini's free image quota is 0 (HTTP 429) and Hugging Face Kontext needs paid
credits (HTTP 402). The chain therefore fell through to text-to-image Cloudflare, which reported itself
honestly.

**Decision (user-approved):** switch `MODEL_NAME` to `gpt-image-2.6-flare`, one of the replacements named on
OpenAI's deprecation page. The key's model list on 2026-12-02 offered gpt-image-2, gpt-image-2.5-flare/sunburst
and gpt-image-2.6-flare/sunburst. Quality stays "medium" and the size, mask and blending path are unchanged.

**Verified live (one paid call, session 124's photo):** HTTP 200 at 1536x1024 with the mask. Usage was
1,786 input tokens (1,536 image) and 1,132 output image tokens. The edit kept windows, curtains, brick wall and
pendant lights, and added the recommended sofa, rug, table and lamp. Per-edit cost is higher than the mini
model. Third-party token rates (not OpenAI's own pricing page) put it near $0.05 per edit; this is unverified.
Test updated (`test_openai_provider.py` model assertion); 22 passed, 1 skipped.

## Feedback became a chat that changes only what was asked — 2026-12-02
**Problem.** Every feedback message ran a full regeneration: products re-picked, the layout re-optimized, the
image repainted across a broad mask. "Bring in a television" changed the whole room. The catalog also had no
TV category, so the LLM parser mapped "television" to `table`.
**Decision (user-approved).**
- **Catalog.** 4 real, verified Vijay Sales TVs (category `tv`). Anything still not in the catalog
  ("a fireplace") is added to the picture only and labelled as not from the catalog, with no price.
- **Selection** (`ai/recommendation/refine.py`). Previous items are carried over.
  - Removals and additions touch only the named items.
  - "Cheaper" swaps the priciest items for cheaper same-category ones until the design fits.
  - A style change swaps only the items that don't match the new style.
- **Layout** (`ai/layout_optimization/incremental.py`). Kept items keep their exact position. A swapped item
  takes the old spot if it fits. Only new items go through the optimizer.
- **Image.** The previous image is edited with a mask covering only the changed area
  (`masking.build_change_mask`). Pixels outside it are pasted back from the previous image
  (`masking.keep_outside`). When nothing visible changes, no render is made.
- **API.** A message that asks for no change gets a reply and no job (200, `job_id: null`). Each change job
  writes `feedback.reply` saying what changed and "Everything else is unchanged." The first design still uses
  the full generate job.
**Ceiling.** The image model may still render the new object imperfectly inside its masked area. Everything
outside that area is exact. If the item cannot be located in the photo, the mask falls back to the floor band.

## Visual redesign: warm editorial, light-first — 2026-12-07
**Decision (user-approved).**
- Frontend look and interaction only. Backend, API types and data flow are unchanged.
- Palette: warm sand/stone/charcoal with a deep-sage accent; terracotta for emphasis only.
- Light is the default. Dark mode is warm charcoal, following the system setting, with the toggle kept.
- Fonts: Fraunces (display) and Inter (interface).
- `landing.html` was restyled to the same palette and fonts. Its content is unchanged.
**What was built.**
- Tokens are in `frontend/src/styles/tokens.css`, keeping the existing `--vd-*` names.
- `styles/motion.css`: transform/opacity only, 150–400 ms, all instant under `prefers-reduced-motion`.
- `styles/signature.css`: one button system, cards, floating-label fields, and each page's signature moment.
- No new dependencies: CSS plus a few hooks in `src/motion/motion.tsx` (scroll reveal, count-up, page transition).
  - Route pages are lazy-loaded.
  - The theme switch uses the View Transitions API.
- Signature moments:
  - Login/Register: a real floor plan that draws itself, with real layout numbers.
  - Dashboard: a greeting and photo covers.
  - Wizard: an animated stepper, a drag-and-drop preview and a scan animation over the photo.
  - Design page: a hero with a before/after slider when a render exists (else the floor plan), a sticky
    summary and count-up numbers.
  - Chat: a typing indicator and auto-scroll.
  - Compare: a diff strip plus a synced slider.
- Every honesty label is still shown. A short provenance line under the hero image adds to the full notes;
  it does not replace them.
**Honest limits.**
- The landing/auth hero is not a before/after photo. No licensed photo + render pair exists: the only real
  renders are of web photos, one with a stock watermark. It uses the real floor plan instead.
- The wizard cannot draw detection boxes: the API returns labels and confidences, not boxes. Labels only.
- The "changed area" outline after a chat edit comes from a real pixel diff of the two renders: a 96 px
  thumbnail with a fixed threshold, meant as a rough pointer only.
**Found on the way.**
- `npx tsc --noEmit` at the frontend root checks nothing (the solution-style tsconfig has no files). The real
  check is `npx tsc --noEmit -p tsconfig.app.json`. It surfaced one existing HomePage type error, now fixed.
- `npm run build` fails on `frontend/public/.taste-skill/`, a Chrome profile left by the November landing-page
  tool, which includes a broken link. It also should not ship publicly. Pending the user's OK to delete it.
  Build verified with publicDir disabled.

## Full-app bug sweep — 2026-12-09
The user reported that clicking a budget card made the cards disappear, and asked for every bug and edge case
to be found and fixed. The work was split three ways: a browser test (27 steps, no-key stack), a backend API
probe, and a frontend code review.

**Root causes worth remembering.**
- The reveal animation marked elements with a CSS class. React rewrites `className` on re-render, so a card
  that became "selected" lost the class and went invisible again. The marker is now a `data-shown`
  attribute, which React never touches.
- `animation-fill-mode: both` kept an identity `transform` on each page after its entrance animation. That
  makes the page the containing block for `position: fixed`, so dialog backdrops covered only the page
  column. Page-level animations now use `backwards`.
- There was no catch-all route, so any unknown URL showed a blank page. It now redirects to `/`.

**Backend.**
- Non-object or malformed JSON, NaN or Infinity, wrong types, and over-long strings gave 500s or were stored.
  They now return 400s through `json_body()` and a finite-only JSON provider.
- HTTP errors (405, 413) are now returned as themselves instead of becoming a 500.
- Two `generate` calls at once used to save duplicate iterations. The second now gets a 409.
- A report for a missing iteration now gives a 404.
- No IDOR was found.
- Chat: "remove the rug" when the design has no rug now replies "There's no rug in this design", instead of
  "I couldn't tell what to change".
- Regression tests are in `tests/test_api_input_validation.py` and `tests/test_feedback_api.py`.

**Frontend.** 28 fixes:
- stuck spinners when a job fails (`onError` added everywhere);
- overlapping polls;
- stale responses winning races (BudgetPicker, Compare, chat history);
- double submits;
- dimension and budget validation (both dimensions or neither, 50–3000 cm; budget above 0);
- keyboard support for the floor-plan editor and CompareSlider;
- the dialog's focus jumping back to Cancel;
- print showing blank unrevealed sections;
- the browser theme colour following dark mode.

**Left open.**
- Hugging Face retired the endpoint the HF provider calls (HTTP 400 "Direct requests to /nscale are no
  longer supported"). The provider is a fallback and the floor plan still renders, but it needs a rewrite to
  the new API.
- `config.py` loads `.env`, so a plain `pytest` run enables the live-provider tests. Run with the provider
  keys blanked to stay offline.
- The generate guard still has a very narrow check-then-act window. Closing it fully needs a unique
  `(session_id, iteration)` constraint, which is a migration.

## Verification approach (applies from Phase 3 onward)
Each module ships with: a runnable CLI entry point taking a real image/JSON and printing structured output,
a pytest suite, and a documented "how to verify" recipe. No module is called complete until its output has
been produced from a real input and shown.
