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
  thrE35: number | null;
  thrH35: number | null;
  c_last4: number | null;
  rule_layer_fired: boolean;
  reasons: string[];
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
