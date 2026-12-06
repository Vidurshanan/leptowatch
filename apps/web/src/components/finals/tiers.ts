import type { Tier } from "@/lib/v2";

export const TIER_COLOR: Record<string, string> = {
  None: "var(--t-none)",
  Watch: "var(--t-watch)",
  Advisory: "var(--t-advisory)",
  Warning: "var(--t-warning)",
  Unverified: "var(--t-unverified)",
};

export const TIER_TEXT: Record<string, string> = {
  None: "var(--ink-2)",
  Watch: "#5a4300",
  Advisory: "#fff",
  Warning: "#fff",
  Unverified: "#3b3526",
};

export const TIER_LABEL: Record<string, string> = {
  None: "No alert",
  Watch: "Watch",
  Advisory: "Advisory",
  Warning: "Warning",
  Unverified: "Unverified",
};

export const TIER_MEANING: Record<string, string> = {
  None: "Surge unlikely in the forecast window",
  Watch: "Surge possible: watch closely, prepare",
  Advisory: "Surge likely: start prevention activity",
  Warning: "Large surge likely: alert hospitals",
  Unverified: "Inputs too old to trust: treat as Elevated",
};

export function tierRank(t: Tier | string): number {
  return { None: 0, Watch: 1, Advisory: 2, Warning: 3, Unverified: 1 }[t as string] ?? 0;
}
