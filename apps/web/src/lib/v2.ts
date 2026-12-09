/** Client for the finals dashboard endpoints (/api/v2). */
import { API_BASE_URL } from "@/lib/api";

export type Tier = "None" | "Watch" | "Advisory" | "Warning" | "Unverified";

export type InputAge = {
  last: string | null;
  age_days: number | null;
  limit_days: number;
  ok: boolean;
  used_by_model: boolean;
  note?: string;
};

export type AreaNow = {
  rdhs: string;
  tier: Tier;
  rule: string;
  model_tier: Exclude<Tier, "Unverified">;
  model_rule: string;
  pE: number | null;
  pH: number | null;
  mu: number | null;
  lo: number | null;
  hi: number | null;
  plan_hi?: number | null;
  thrE35: number | null;
  thrH35: number | null;
  c_last4: number | null;
  rule_layer_fired: boolean;
  reasons: string[];
  field?: FieldConditions | null;
  next2?: { pE: number | null; mu: number | null; lo: number | null; hi: number | null; thrE12: number | null; weeks: [string, string] } | null;
  post_flood?: { fire: boolean; rain_z: number | null; since: string | null } | null;
  post_flood_fired?: boolean;
};

export type NowResponse = {
  issue_week: string;
  target_window: { start: string; end: string };
  data_ok: boolean;
  problems: string[];
  inputs: Record<string, InputAge>;
  thresholds: Record<string, number>;
  tier_counts: Record<string, number>;
  areas: AreaNow[];
  model: { version: string; trained_through: string; status: string };
  current_week: string;
  latest_issue_week: string;
  latest_accepted_case_week: string | null;
};

export type DistrictResponse = {
  issue_week: string;
  target_window: { start: string; end: string };
  area: AreaNow;
  inputs: Record<string, InputAge>;
  data_ok: boolean;
  history: { week: string; cases: number | null; status: string; elevated_per_week: number | null; high_per_week: number | null }[];
  rain: { week: string; rain_mm: number | null; normal_mm: number | null; soil: number | null }[];
  rain_forecast_7d_mm: number | null;
  publication_lag_weeks: number;
};

export type AlertStats = { recall: number; precision: number; false_alarms_per_area_year: number };
export type ProofBlock = {
  "Watch or higher": AlertStats;
  "Advisory or higher": AlertStats;
  Warning: AlertStats;
  interval_80_coverage: number;
  surge_episodes: number;
  episodes_flagged_by_onset: number | null;
  median_lead_weeks?: number | null;
  lead_3w_or_more_share?: number | null;
  base_rate: number;
};
export type ProofResponse = {
  models: { model: string; mae: number; n: number }[];
  period: string;
  locked_test: string;
  "2012-2024": ProofBlock;
  "2019-2024": ProofBlock;
  h1: {
    status: string;
    note?: string;
    design?: string;
    results?: Record<string, { mae_without: number; mae_with: number; mae_gain: { estimate: number; ci95: [number, number] }; verdict: string }>;
  };
};

export type ReplayArea = { tier: string; pE: number | null; surge: boolean | null; actual: number | null; mu: number | null; lo: number | null; hi: number | null; thrE35: number | null };
export type ReplayResponse = {
  year: number;
  weeks: { issue_week: string; areas: Record<string, ReplayArea>; n_alert: number; n_surge: number; n_known: number }[];
  note: string;
};

export type SourceItem = {
  key: string;
  name: string;
  used_by_model: boolean;
  source: string;
  url: string;
  how: string;
  coverage: string;
  last_observation: string | null;
  age_days: number | null;
  status: "fresh" | "stale" | "missing" | "static";
  typical_delay?: string;
  licence: string;
  fetched_at?: string | null;
  rows?: number;
};
export type SourcesResponse = {
  generated_at: string;
  items: SourceItem[];
  refresh_log: Record<string, { ok: boolean; at: string; detail: unknown }>;
  diseases: {
    coverage?: Record<string, { label: string; first_week: string; last_week: string; rows: number; sources: string[] }>;
    leptospirosis_cross_check_vs_DISC?: { rows_compared: number; exact_agreement: number; within_1_case: number; period: string[] };
  };
  last_refresh_attempt?: { attempted_at: string; errors: string[] } | null;
};

export type DiseaseInfo = {
  key: string;
  label: string;
  route: string;
  env_link: string;
  first_week: string;
  last_week: string;
  age_days: number;
  sources: string[];
  national_cases_last_52w: number;
};
export type DiseaseArea = {
  rdhs: string;
  tier: Exclude<Tier, "Unverified">;
  pE: number | null;
  pH: number | null;
  mu: number | null;
  lo: number | null;
  hi: number | null;
  thrE: number | null;
  thrH: number | null;
  last_week_cases: number | null;
  last_4w: number | null;
  aberration: boolean;
  provisional_spike?: boolean;
};
export type DiseaseLatest = {
  disease: string;
  label: string;
  route: string;
  env_link: string;
  as_of_week: string;
  forecast_window: { start: string; end: string };
  latest_data_week: string;
  data_age_days: number;
  tier_counts: Record<string, number>;
  areas: DiseaseArea[];
  skill: {
    available: boolean;
    years?: number[];
    n?: number;
    mae_engine?: number;
    mae_seasonal_average?: number;
    skill_vs_seasonal?: number;
    watch_recall?: number;
    watch_precision?: number;
    surge_rate?: number;
  };
  rain_link: { available: boolean; note?: string; by_lag?: { lag_weeks: number; r: number | null }[]; strongest_lag_weeks?: number; strongest_r?: number };
  method: string;
  quality_flags?: { repeated_weeks: number; isolated_spikes: number; examples: { week_start: string; rdhs: string; value?: number; reason: string }[] };
};
export type DiseaseSeries = { disease: string; rdhs: string; points: { week: string; cases: number | null; elevated_per_week: number | null }[] };

export type WhatIfArea = { rdhs: string; tier: Tier; rule: string; pE: number | null; mu: number | null; base_tier: Tier; base_pE: number | null; base_mu: number | null; changed: boolean };
export type WhatIfResponse = { issue_week: string; rain_pct: number; areas: WhatIfArea[]; changed: number; tier_counts: Record<string, number>; base_tier_counts: Record<string, number>; note: string };
export type DriversResponse = { detector: string; note: string; heads: Record<string, { groups: { group: string; share: number }[]; top_features: { feature: string; share: number }[] }> };
export type QualityResponse = {
  available: boolean; note?: string; pdfs?: number; accepted?: number; held_for_review?: number; categories?: Record<string, number>;
  week_anomalies?: number; duplicates?: number; ytd_exact_share?: number | null; median_upload_lag_weeks?: number | null;
  latest_week_start?: string; weeks_last_year_with_all_26?: number; weeks_last_year?: number;
  review_queue_tail?: Record<string, string>[]; review_queue_rows?: number;
};
export type AutoStep = { new_pdfs?: number; rebuilt?: boolean; last_run?: string; next_run?: string; ok?: boolean | null; skipped?: boolean; note?: string; errors?: string[]; rain_last_day?: string | null };
export type AutoStatus = { enabled: boolean; started_at: string | null; env_every_hours: number; wer_every_hours: number; pdf_tools_available: boolean; env: AutoStep; wer: AutoStep; how_to_disable: string };
export type MatrixCell = { tier: Tier; pE: number | null; model: string; unverified?: boolean; generic_tier?: Tier; rain_pct: number | null; rain_primed: boolean };
export type MatrixDisease = { key: string; label: string; as_of_week: string; data_age_days: number; lag_weeks: [number, number]; rain_sensitive: boolean; rain_r: number | null; rain_window: [string, string] | null; engine: string; skill_vs_seasonal: number | null; actions: string[] };
export type MatrixArea = { rdhs: string; cells: Record<string, MatrixCell>; n_flagged: number; flagged: string[]; rain_primed: string[]; score: number };
export type MatrixResponse = { diseases: MatrixDisease[]; areas: MatrixArea[]; rain_as_of_week: string | null; shared: string[]; note: string };

export type LagCorr = { lag_weeks: number; r: number | null; n: number };
export type FieldConditions = { state: "saturated" | "wetter than usual" | "usual" | "dry"; z: number; cultivation_window: boolean; soil_4w: number | null };
export type SoilGroup = { weeks: number; share: number; surge_rate: number; surge_rate_other: number; mean_forecast_chance: number; mean_forecast_chance_other: number; forecast_bias_log: number; forecast_bias_log_ci95: [number, number] };
export type SoilLink = {
  status: string; run_at: string; source: string; design: string; coverage: Record<string, number>; n_forecasts: number; saturation_rule: string;
  results: Record<string, { mae_without: number; mae_with: number; mae_gain: { estimate: number; ci95: [number, number] }; pr_auc_gain: { estimate: number; ci95: [number, number] }; years_improved: number; years: number; verdict: string }>;
  descriptive: { n: number; saturated: SoilGroup; saturated_in_cultivation_window: SoilGroup; dry: SoilGroup; by_district_corr_soil_vs_forecast_miss: Record<string, number> };
};
export type EvidenceResponse = {
  soil_link?: SoilLink | null;
  funnel: { step: string; value: number | null }[];
  held_for_review: number | null;
  cross_check: { rows_compared: number; exact_agreement: number; within_1_case: number; period: [string, string] } | null;
  coverage: { key: string; name: string; used_by_model: boolean; start: string | null; end: string | null; status: string }[];
  coverage_by_year: { year: number; coverage: number; n: number }[];
  reliability: { p_mid: number; predicted: number; observed: number; n: number }[];
  brier: number; brier_climatology: number;
  env_available: boolean; areas: string[];
  rain_vs_cases?: LagCorr[]; soil_vs_cases?: LagCorr[]; rain_soil_r?: number | null;
  series_area?: string;
  series?: { week: string; rain_mm: number | null; rain_normal: number | null; soil: number | null; soil_normal: number | null; cases: number | null }[];
  feature_coverage: Record<string, number>;
  h1: ProofResponse["h1"];
  drivers: DriversResponse;
  asof: { case_lag_weeks: number; env_lag_weeks: number; horizon: [number, number]; leakage_test: string };
};
export type MitRow = { option: string; recall: number; precision: number; false_alarms_per_area_year: number };
export type MitMatched = { recall: number; area_years: number; base_rate: number; false_alarm_reduction_vs_B2: number; false_alarm_reduction_vs_B2_ci95: [number, number]; auc: Record<string, number>; brier: Record<string, number> } & Record<string, unknown>;
export type MitigationsResponse = {
  status: "done" | "pending"; note?: string; scope?: string;
  wis?: { rows: { model: string; wis: number; wis_2019_2024: number }[]; blend_vs: Record<string, { gain: number; gain_ci95: [number, number]; relative: number; n: number }>; n: number };
  matched_recall?: Record<string, MitMatched>;
  watch?: { period: string; base_rate: number; curve: MitRow[]; persistence: MitRow; queue_top_k: { top_k: number; precision: number }[];
    false_alarms_near_miss: { n: number; share_at_least_half_of_surge_level: number; share_at_least_75pct: number };
    recalibration_tried: { brier_raw: number; brier_recalibrated: number; verdict: string } };
  tail?: { top_decile_cut: number; n_top: number; years: string; mean_actual_top: number; mean_forecast_top: number; flagged_watch_or_higher_top: number;
    flagged_advisory_or_higher_top: number; flagged_watch_or_higher_all: number; upper_975_covers_top: number; upper_975_covers_all: number;
    recalibrated_mean: { mae_before: number; mae_after: number; top_forecast_after: number; verdict: string };
    level_conformal_upper: { cover_all_before: number; cover_all_after: number; cover_top_before: number; cover_top_after: number; extra_width_cases: number; verdict: string } };
  stale?: { what: string } & Record<"A" | "B", { mae_fresh: number; mae_5w_staler: number; auc_fresh: number; auc_5w_staler: number; n: number }>;
};
export type DetStat = { recall: number; precision: number; false_alarms_per_area_year: number; alerts_per_area_year: number; surge_weeks: number; episodes?: number; caught_by_onset?: number | null };
export type EvaluationResponse = {
  status: "done" | "pending"; note?: string; scope?: string; zones?: Record<string, string[]>;
  detectors?: Record<string, Record<string, DetStat>>;
  detector_D_radar_pilot?: { districts: string[]; years: string; weeks_fired: number; weeks: number; alone: DetStat; tiers: DetStat; tiers_plus_radar_D: DetStat; note: string };
  by_zone?: Record<string, { districts: number; forecasts: number; mae: number; mae_B2: number; wis: number; coverage_80: number; brier: number; watch_2019_2024: DetStat }>;
  by_district?: Record<string, DetStat & { zone: string }>;
  coverage_by_district?: Record<string, number>; coverage_by_horizon?: Record<string, number>; coverage_by_district_outside_70_90?: Record<string, number>;
  abstention?: { rule: string; weeks_unverified: number; weeks_forecast: number; mae_unverified: number; mae_forecast: number; relative_error_unverified: number; relative_error_forecast: number; five_weeks_staler_case_data?: { A: { mae_fresh: number; mae_5w_staler: number } } };
  miss_log?: { episodes: number; missed: number; missed_share: number; caught_late_within_3_weeks: number; by_cause: Record<string, number>; by_zone: Record<string, number> };
  miss_log_rows?: { rdhs: string; zone: string; onset_issue_week: string; year: number; actual_3wk: number; surge_level: number; max_probability_before_onset: number | string; caught_late_within_3_weeks: boolean; cause: string }[];
  horizon12?: { design: string; results: { n: number; mae: Record<string, number>; wis: number; interval_80_coverage: number; brier: number; brier_climatology: number; surge_base_rate: number; mae_2019_2024: Record<string, number> } & Record<string, unknown> } | null;
};
export type Phone = { label: string; number: string };
export type Contact = { rdhs?: string; office: string; province?: string; phones: Phone[]; email: string | null; fax?: string; role?: string; sources: string[]; checked_on: string | null; verified: boolean; note?: string };
export type RespondEvent = { at: string; action: string; rdhs: string | null; issue_week: string | null; user: string; detail: Record<string, string>; simulated: boolean };
export type RespondRow = AreaNow & { state: "new" | "acknowledged" | "escalated" | "closed"; checklist_done: string[]; other_diseases: string[]; contact: Contact; message: { subject: string; body: string; sms: string }; events: RespondEvent[] };
export type LedgerSummary = { entries: { issue_week: string; committed_at: string; hash: string; prev_hash: string; n: number; alerts: number }[]; valid: boolean; count: number };
export type RespondDesk = {
  issue_week: string; target_window: { start: string; end: string }; data_ok: boolean; problems: string[]; inputs: Record<string, InputAge>;
  tier_counts: Record<string, number>; ack_due: string; ack_hours: number; overdue: boolean; rows: RespondRow[];
  decisions: { key: string; label: string }[]; national: Contact[]; contacts_status: string; contacts_checked_on: string | null;
  log: RespondEvent[]; ledger: LedgerSummary; scope: string;
  sending?: { telegram: boolean; email: boolean; enabled: boolean; dry_run: boolean; audience: string };
};
export type MohArea = { moh: string; area_km2?: number | null; population?: number; cropland_ha?: number; pop_on_cropland?: number; soil_anom_z?: number | null; soil_source?: string; score?: number };
export type MohRanking = { rdhs: string; status: "ranked" | "pending" | "missing"; n?: number; areas: MohArea[]; note?: string; computed_at?: string | null; wetness_window?: string | null; soil_fallbacks?: number };
type AlertStat = { recall: number; precision: number; false_alarms_per_area_year: number; alerts_per_area_year?: number; surge_weeks?: number; episodes?: number; caught_by_onset?: number | null; median_lead_weeks?: number | null };
type Gain = { estimate: number; ci95: [number, number] };
export type LockedResponse = {
  status: "done" | "not_run"; note?: string; run_at?: string; git_commit?: string; sha256?: Record<string, string | null>;
  results?: {
    period: { issue_from: string; issue_to: string; issue_weeks: number; forecasts: number; surge_weeks: number; surge_rate: number };
    mae: Record<string, number>; mae_gain_vs: Record<string, Gain>; wis: Record<string, number>; wis_gain_vs_B2: Gain;
    coverage_80: number; brier: Record<string, number>; watch: AlertStat; tier_counts: Record<string, number>; tiers_in_use: AlertStat; b2_as_alert: AlertStat;
    by_zone: Record<string, { mae: number; mae_B2: number; coverage_80: number; recall: number; precision: number; false_alarms_per_area_year: number }>;
    horizon12?: { mae: number; mae_B0: number; mae_B1: number; coverage_80: number; brier: number; brier_climatology: number; watch: AlertStat };
  };
};
// ---- v16: Forecast Simulator, notification dry run, backtests of weekly horizons and adaptive ranges
export type SimWeek = { h: number; week: string; mu: number | null; lo: number | null; hi: number | null; actual?: number | null };
export type SimCase = { week: string; cases: number | null };
export type SimHistory = {
  mode: "history"; rdhs: string; issue_week: string; weeks_available: { first: string; last: string }; target_window: { start: string; end: string };
  outlook: { tier: Tier; pE: number | null; mu: number | null; lo: number | null; hi: number | null; lo_aci: number | null; hi_aci: number | null; thrE35: number | null; actual: number | null; surge: boolean | null; inside_range: boolean | null };
  weekly: SimWeek[]; cases: SimCase[]; note: string;
};
export type SimLatest = {
  mode: "latest"; rdhs: string; issue_week: string; target_window: { start: string; end: string }; data_ok: boolean; problems: string[];
  outlook: { tier: Tier; model_tier: Tier; rule: string; pE: number | null; pH: number | null; mu: number | null; lo: number | null; hi: number | null; plan_hi: number | null; thrE35: number | null; reasons: string[] };
  next2: { pE: number | null; mu: number | null; lo: number | null; hi: number | null; weeks: string[] } | null;
  weekly: SimWeek[]; cases: SimCase[]; weekly_note: string | null; model: { version?: string; trained_through: string; status: string };
};
export type SimWhatIf = {
  mode: "whatif"; label: string; rdhs: string; issue_week: string; rain_pct: number; outlook: WhatIfArea; weekly: SimWeek[]; weekly_as_observed: SimWeek[];
  island: { changed: number; tier_counts: Record<string, number>; base_tier_counts: Record<string, number> }; note: string;
};
export type DryRun = {
  sent: false; network_calls: number; issue_week: string; rdhs: string; audience: string;
  channels: { channel: string; configured: boolean; to: string; text: string; subject?: string; button?: string; callback?: string }[];
  escalation_after_hours: number; escalation_text: string; note: string;
};
type PeriodMae = { n: number; mae: number; mae_B0_last_year: number; mae_B1_seasonal: number };
export type AciScore = { coverage: number; mean_width: number; districts_70_90: number; district_min: number; district_max: number; worst_52wk: number; best_52wk: number };
export type Experiments = {
  weekly: { results: Record<string, { "2013-2024": PeriodMae; "2019-2024": PeriodMae; coverage80_2019_2024: number; conformal_margin: number }>; scope: string } | null;
  aci: { results: Record<string, Record<"2013-2024" | "2019-2024", AciScore>>; n: number; feedback_delay_weeks: number; scope: string } | null;
};

async function get<T>(path: string): Promise<T> {
  const res = await fetch(`${API_BASE_URL}/api/v2${path}`, { cache: "no-store" });
  if (!res.ok) {
    let detail = `${res.status} ${res.statusText}`;
    try {
      const j = await res.json();
      if (j?.detail) detail = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail);
    } catch {
      /* ignore */
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export const v2 = {
  now: (issue?: string) => get<NowResponse>(`/now${issue ? `?issue=${issue}` : ""}`),
  district: (rdhs: string, issue?: string) =>
    get<DistrictResponse>(`/district/${encodeURIComponent(rdhs)}${issue ? `?issue=${issue}` : ""}`),
  proof: () => get<ProofResponse>("/proof"),
  replay: (year: number) => get<ReplayResponse>(`/replay/${year}`),
  sources: () => get<SourcesResponse>("/sources"),
  diseases: () => get<{ diseases: DiseaseInfo[] }>("/diseases"),
  disease: (key: string) => get<DiseaseLatest>(`/diseases/${key}`),
  diseaseSeries: (key: string, rdhs: string) => get<DiseaseSeries>(`/diseases/${key}/${encodeURIComponent(rdhs)}`),
  whatif: (rainPct: number, issue?: string) => get<WhatIfResponse>(`/whatif?rain_pct=${rainPct}${issue ? `&issue=${issue}` : ""}`),
  drivers: () => get<DriversResponse>("/drivers"),
  mitigations: () => get<MitigationsResponse>("/mitigations"),
  evaluation: () => get<EvaluationResponse>("/evaluation"),
  locked: () => get<LockedResponse>("/locked"),
  quality: () => get<QualityResponse>("/quality"),
  auto: () => get<AutoStatus>("/auto"),
  matrix: () => get<MatrixResponse>("/matrix"),
  evidence: (rdhs?: string) => get<EvidenceResponse>(`/evidence${rdhs ? `?rdhs=${encodeURIComponent(rdhs)}` : ""}`),
  respond: () => get<RespondDesk>("/respond"),
  moh: (rdhs: string) => get<MohRanking>(`/moh/${encodeURIComponent(rdhs)}`),
  act: async (body: { action: string; rdhs?: string | null; issue_week?: string; detail?: Record<string, string> }) => {
    const res = await fetch(`${API_BASE_URL}/api/v2/respond/act`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    if (!res.ok) throw new Error(`${res.status} ${res.statusText}`);
    return res.json();
  },
  sendTeam: async (rdhs: string) => {
    const res = await fetch(`${API_BASE_URL}/api/v2/respond/send`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ rdhs }) });
    if (!res.ok) throw new Error(`${res.status} ${res.statusText}`);
    return res.json() as Promise<{ ok: boolean; sent: { channel: string }[]; errors: string[] }>;
  },
  dryRun: async (rdhs: string) => {
    const res = await fetch(`${API_BASE_URL}/api/v2/respond/dryrun`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ rdhs }) });
    if (!res.ok) throw new Error(`${res.status} ${res.statusText}`);
    return res.json() as Promise<DryRun>;
  },
  simHistory: (rdhs: string, issue?: string) => get<SimHistory>(`/sim/history/${encodeURIComponent(rdhs)}${issue ? `?issue=${issue}` : ""}`),
  simLatest: (rdhs: string) => get<SimLatest>(`/sim/latest/${encodeURIComponent(rdhs)}`),
  simWhatIf: (rdhs: string, rainPct: number) => get<SimWhatIf>(`/sim/whatif/${encodeURIComponent(rdhs)}?rain_pct=${rainPct}`),
  experiments: () => get<Experiments>("/experiments"),
  commitLedger: async () => {
    const res = await fetch(`${API_BASE_URL}/api/v2/respond/ledger/commit`, { method: "POST" });
    if (!res.ok) throw new Error(`${res.status} ${res.statusText}`);
    return res.json() as Promise<LedgerSummary & { already_committed: boolean }>;
  },
  refreshEnv: async () => {
    const res = await fetch(`${API_BASE_URL}/api/v2/refresh/env`, { method: "POST" });
    if (!res.ok) throw new Error(`${res.status} ${res.statusText}`);
    return res.json() as Promise<{ ok: boolean; errors: string[]; rain_mm_last_day: string | null }>;
  },
};

// ---------------------------------------------------------------- formatting
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
export function fmtDate(iso: string | null | undefined, withYear = true): string {
  if (!iso) return "–";
  const [y, m, d] = iso.slice(0, 10).split("-").map(Number);
  return `${d} ${MONTHS[m - 1]}${withYear ? ` ${y}` : ""}`;
}
export function fmtRange(a: string, b: string): string {
  const sameYear = a.slice(0, 4) === b.slice(0, 4);
  return `${fmtDate(a, !sameYear)} – ${fmtDate(b)}`;
}
export function pct(x: number | null | undefined, digits = 0): string {
  return x === null || x === undefined ? "–" : `${(x * 100).toFixed(digits)}%`;
}
export function num(x: number | null | undefined, digits = 0): string {
  return x === null || x === undefined ? "–" : x.toFixed(digits);
}
