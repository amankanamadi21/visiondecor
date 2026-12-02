// Mirrors backend/api response shapes. Kept in one place so a backend field
// rename surfaces as a single TypeScript error here, not a silent runtime bug.

export interface User {
  id: number;
  email: string;
  name: string;
}

export type RoomType = "living_room" | "bedroom" | "office" | "study_room" | "other";
export type SessionStatus = "draft" | "analyzing" | "ready" | "error";
// FR-3 style categories, exactly as named in the report.
export type Style = "Modern" | "Minimalist" | "Contemporary" | "Traditional" | "Industrial" | "Scandinavian";

export interface DesignSession {
  id: number;
  room_type: RoomType | null;
  title: string | null;
  status: SessionStatus;
  preferred_style: Style | null;
  preferred_colors: string[] | null;
  budget: number | null;
  currency: string;
  // Upfront room-customization choices (2026-11-09) — set once via the
  // wizard's "your existing furniture" step, before the first generate call.
  keep_categories: string[];
  replace_categories: string[];
  reduce_crowding: boolean;
  home_id: number | null;
  created_at: string;
  updated_at: string;
}

export type JobStage =
  | "preprocess"
  | "room_analysis"
  | "style_recognition"
  | "recommendation"
  | "layout_optimization"
  | "visualization"
  | "generate_design"
  | "regenerate_visualization";
export type JobStatus = "queued" | "running" | "done" | "failed";

export interface Job {
  id: number;
  session_id: number;
  stage: JobStage;
  status: JobStatus;
  progress: number;
  error_code: string | null;
  error_message: string | null;
  started_at: string | null;
  finished_at: string | null;
}

export interface RoomImage {
  id: number;
  width: number;
  height: number;
}

export interface CatalogItem {
  id: number;
  name: string;
  category: string;
  color: string;
  price: number;
  currency: string;
  width_cm: number;
  depth_cm: number;
  height_cm: number;
  image_url: string;
  data_source: string; // "REAL" as of 2026-09-09 (was "MOCK") — see PLAN.md
  // Real, manually-researched retailer link + the date its price/link was
  // last checked — null only for a genuinely MOCK row (none currently seeded).
  product_url: string | null;
  price_verified_at: string | null;
}

export interface RecommendationItem {
  id: number;
  action: "add" | "keep" | "remove" | "replace";
  score_breakdown: {
    style_match: number;
    color_match: number;
    budget_fit: number;
    space_fit: number;
    affinity: number;
    principle_citations: string[];
    // 2026-11-11 "why this item?": absent on designs generated before then.
    candidates_considered?: number;
    runner_up?: RunnerUp | null;
  };
  rationale: string;
  quantity: number;
  catalog_item: CatalogItem;
}

export type ScoreFactor = "style_match" | "color_match" | "budget_fit" | "space_fit" | "affinity";

export interface RunnerUp {
  catalog_item_id: number;
  name: string;
  price: number;
  total_score: number;
  chosen_total_score: number;
  deciding_factor: ScoreFactor | null;
}

export interface BudgetVariant {
  name: "saver" | "current" | "premium";
  factor: number;
  budget: number;
  total_cost: number;
  within_budget: boolean;
  items: { catalog_item_id: number; name: string; category: string; price: number; action: string }[];
}

export interface Recommendation {
  id: number;
  iteration: number;
  total_cost: number;
  budget: number;
  within_budget: boolean;
  palette: { preferred_colors: string[]; chosen_item_colors: string[] };
  created_at: string;
  items: RecommendationItem[];
  is_sample_room: boolean;
}

export interface DetectedItem {
  label: string;
  confidence: number;
}

export interface ConfirmedGeometry {
  width_cm: number;
  depth_cm: number;
  height_cm: number;
  x_cm: number;
  y_cm: number;
  rotation_deg: number;
}

// A furniture entry additionally carries an id and confirmation state
// (2026-09-08) so the UI can offer "add real dimensions" — see
// ai/room_analysis/db_adapter.py's confirm_detected_object_geometry.
export interface DetectedFurnitureItem extends DetectedItem {
  id: number;
  // The catalog category this item maps to (e.g. "cabinet", "sofa"), or
  // null when it's display-only — too uncertain, or no catalog match at
  // all. Only a non-null category is eligible for the wizard's upfront
  // "keep this, or get something new?" question.
  category: string | null;
  can_confirm_geometry: boolean;
  confirmed: boolean;
  // Set only for an item seen in an extra photo (2, 3) and not in an
  // earlier one — 2026-11-11 multi-photo rooms.
  photo?: number;
  confirmed_geometry: ConfirmedGeometry | null;
}

// 2026-09-08 CV batch (FR-2, Report Issue R-07) — "real_cv" for a genuine
// photo (pretrained YOLO + ADE20K segmentation; confident furniture here
// reduces the room's estimated free space, see PLAN.md's "area-only
// reservation" decision), "fixture_ground_truth" for a recognized sample room.
// A pixel-space "does this overlap a door/window in the photo" heuristic
// (ai/room_analysis/condition_check.py) — only ever populated for a real
// photo, never a sample room (see backend/api/design.py's _spatial_findings).
export interface DetectedObjectFinding {
  message: string;
  severity: "warning";
}

export interface DetectedObjects {
  source: "real_cv" | "fixture_ground_truth";
  furniture: DetectedFurnitureItem[];
  architectural: DetectedItem[];
  findings: DetectedObjectFinding[];
}

export interface StyleResult {
  style: {
    predicted_style: Style;
    confidence: number;
    alternatives: { style: Style; confidence: number }[];
    abstained: boolean;
    model_name: string;
  };
  is_sample_room: boolean;
  // The main photo plus any extra photos of the same room analysed with it.
  photo_count: number;
  has_known_dimensions: boolean;
  room_width_cm: number | null;
  room_length_cm: number | null;
  detected_objects: DetectedObjects;
  // Sample rooms: a frontend-relative /samples/<name>.jpg (public, same
  // origin as the frontend). Real photos: a backend-relative
  // /api/sessions/.../original-photo (needs API_BASE). null if unavailable.
  original_photo_url: string | null;
  free_space_ratio: number | null;
  room_condition: string;
}

export interface LayoutObject {
  id: number;
  label: string;
  x_cm: number;
  y_cm: number;
  width_cm: number;
  depth_cm: number;
  rotation_deg: number;
  is_existing: boolean;
  catalog_item_id: number | null;
  category: string | null;
}

export interface RoomOpening {
  kind: "door" | "window";
  wall: "north" | "south" | "east" | "west";
  position_cm: number;
  width_cm: number;
}

export interface RoomGeometry {
  width_cm: number;
  length_cm: number;
  openings: RoomOpening[];
}

export interface VisualizationInfo {
  id: number;
  provider: string;
  structure_preserving: boolean;
  structure_similarity: number | null;
  cache_hit: boolean;
  image_url: string;
}

export interface Layout {
  id: number;
  layout_score: number;
  score_breakdown: {
    space_utilization: number;
    accessibility: number;
    movement_flow: number;
    visual_balance: number;
    functionality: number;
  };
  constraints_satisfied: Record<string, boolean>;
  algorithm: string;
  iterations: number;
  objects: LayoutObject[];
  is_sample_room: boolean;
  room: RoomGeometry | null;
  floorplan_svg: string | null;
  visualization: VisualizationInfo | null;
}

export interface IterationSummary {
  iteration: number;
  created_at: string;
  total_cost: number;
  within_budget: boolean;
  layout_score: number | null;
  item_count: number;
}

export interface StructuredDeltas {
  keep_item_ids: number[];
  remove_item_ids: number[];
  style_shift: Style | null;
  budget_delta: number | null;
  crowding_shift: "less" | "more" | null;
  wall_color: string | null;
  requested_categories: string[];
  notes: string;
}

export interface FeedbackEntry {
  id: number;
  raw_text: string;
  structured_deltas: StructuredDeltas;
  rating: number | null;
  reply?: string | null;
  created_at?: string | null;
}

// Whole-home planning (2026-11-11): a home groups rooms (designs) under one
// budget; suggested_budget is the room's floor-area share of it, null when
// the room has no dimensions or the home has no budget.
export interface HomeRoom extends DesignSession {
  area_m2: number | null;
  spend: number | null;
  suggested_budget: number | null;
}

export interface Home {
  id: number;
  name: string;
  budget: number | null;
  currency: string;
  preferred_style: Style | null;
  preferred_colors: string[] | null;
  created_at: string;
  rooms: HomeRoom[];
  total_spend: number;
}

// Wizard budget step (2026-11-12): totals priced from real catalog items for
// the categories generation would fill — see GET .../budget-suggestions.
export interface BudgetSuggestions {
  currency: string;
  categories: string[];
  prices_checked: string | null;
  tiers: { name: "saver" | "recommended" | "premium"; total: number; items: { category: string; price: number }[] }[];
  skipped: string[];
}
