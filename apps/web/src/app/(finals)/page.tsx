"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Area,
  Bar,
  CartesianGrid,
  ComposedChart,
  Line,
  ReferenceArea,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Freshness } from "@/components/finals/freshness";
import { ErrorBox, Loading } from "@/components/finals/states";
import { SriLankaMap, type MapCell } from "@/components/finals/sri-lanka-map";
import { TierChip } from "@/components/finals/tier-chip";
import { TIER_COLOR, TIER_MEANING } from "@/components/finals/tiers";
import Link from "next/link";
import { fmtDate, fmtRange, num, pct, v2, type DistrictResponse, type MatrixResponse, type NowResponse, type WhatIfResponse } from "@/lib/v2";

const PRESETS = [
  { label: "This week", issue: undefined as string | undefined },
  { label: "Oct 2024 (record year)", issue: "2024-10-05" },
];

export default function ThisWeekPage() {
  const [issue, setIssue] = useState<string | undefined>(undefined);
  const [now, setNow] = useState<NowResponse | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [sel, setSel] = useState<string | null>(null);
  const [detail, setDetail] = useState<DistrictResponse | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const [refreshMsg, setRefreshMsg] = useState<string | null>(null);
  const [matrix, setMatrix] = useState<MatrixResponse | null>(null);
  useEffect(() => {
    v2.matrix().then(setMatrix).catch(() => setMatrix(null));
  }, []);

  const load = useCallback(() => {
    v2.now(issue)
      .then((d) => {
        setErr(null);
        setNow(d);
        setSel((s) => (s && d.areas.some((a) => a.rdhs === s) ? s : d.areas[0]?.rdhs ?? null));
      })
      .catch((e) => setErr(String(e.message ?? e)));
  }, [issue]);
  useEffect(load, [load]);

  useEffect(() => {
    if (!sel || !now) return;
    v2.district(sel, now.issue_week).then(setDetail).catch(() => setDetail(null));
  }, [sel, now]);

  const cells = useMemo(() => {
    const out: Record<string, MapCell> = {};
    now?.areas.forEach((a) => {
      out[a.rdhs] = {
        fill: TIER_COLOR[a.model_tier],
        hatch: a.tier === "Unverified",
        title: `${a.rdhs}: ${a.tier === "Unverified" ? `Unverified (model: ${a.model_tier})` : a.tier} · P(surge) ${pct(a.pE)}`,
      };
    });
    return out;
  }, [now]);

  const refresh = async () => {
    setRefreshing(true);
    setRefreshMsg(null);
    try {
      const r = await v2.refreshEnv();
      setRefreshMsg(r.ok ? `Rainfall updated to ${fmtDate(r.rain_mm_last_day)}` : `Could not reach Open-Meteo: kept the saved copy (${r.errors[0] ?? ""})`);
      load();
    } catch (e) {
      setRefreshMsg(`Refresh failed: ${String((e as Error).message)}`);
    } finally {
      setRefreshing(false);
    }
  };

  if (err) return <ErrorBox msg={err} />;
  if (!now) return <Loading />;
  const area = now.areas.find((a) => a.rdhs === sel) ?? now.areas[0];

  return (
    <div className="space-y-4">
      {/* headline row */}
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="kicker">Issued Monday {fmtDate(now.issue_week)}</div>
          <h1 className="serif mt-1 text-[28px] font-semibold leading-tight tracking-tight">
            Where will leptospirosis surge {fmtRange(now.target_window.start, now.target_window.end)}?
          </h1>
          <p className="muted mt-1 text-[13.5px]">
            Probability that reported cases in weeks +3 to +5 exceed each district&apos;s usual level for this time of year.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <div className="seg">
            {PRESETS.map((p) => (
              <button key={p.label} aria-pressed={issue === p.issue} onClick={() => setIssue(p.issue)}>{p.label}</button>
            ))}
          </div>
          <input
            type="date"
            className="btn"
            value={issue ?? ""}
            max={now.current_week}
            onChange={(e) => e.target.value && setIssue(e.target.value)}
            title="Pick any issue week"
          />
        </div>
      </div>

      {!now.data_ok && (
        <div className="card flex flex-wrap items-center gap-x-4 gap-y-1 px-4 py-2.5 text-[13px]" style={{ background: "#fbf3df", borderColor: "#e9d6a4" }}>
          <span className="chip" style={{ background: "repeating-linear-gradient(135deg, #e2d6b4 0 4px, #f3ecd8 4px 8px)", border: "1px solid #b9ab84" }}>Unverified</span>
          <span className="min-w-0 flex-1">
            <b>Too old to verify</b>: {now.problems.join(" · ")}. Hatched districts show the model&apos;s tier but are treated as Elevated: missing data never reads as &ldquo;safe&rdquo;.
          </span>
          {issue === undefined && (
            <button className="btn btn-primary" onClick={refresh} disabled={refreshing}>
              {refreshing ? <span className="pulse">Fetching…</span> : "Fetch latest rainfall now"}
            </button>
          )}
          {refreshMsg && <span className="w-full text-[12px] muted">{refreshMsg}</span>}
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-[290px_minmax(360px,440px)_1fr]">
        {/* ranked list */}
        <section className="card overflow-hidden">
          <div className="flex items-center justify-between border-b px-4 py-2.5">
            <span className="kicker">26 districts by risk</span>
            <span className="text-[11px] faint">P(surge)</span>
          </div>
          <ol className="max-h-[588px] overflow-y-auto">
            {now.areas.map((a, i) => (
              <li key={a.rdhs}>
                <button
                  onClick={() => setSel(a.rdhs)}
                  className="grid w-full grid-cols-[18px_1fr_auto_44px] items-center gap-2 px-4 py-[7px] text-left text-[13px] hover:bg-[#f3eee3]"
                  style={{ background: a.rdhs === sel ? "#efe9dc" : undefined }}
                >
                  <span className="faint tnum text-[11px]">{i + 1}</span>
                  <span className="truncate">{a.rdhs}</span>
                  <span className="inline-block h-2.5 w-2.5 rounded-sm" style={{ background: TIER_COLOR[a.model_tier], outline: a.tier === "Unverified" ? "1px dashed #8b7d55" : undefined, outlineOffset: 1 }} />
                  <span className="tnum text-right font-medium">{pct(a.pE)}</span>
                </button>
              </li>
            ))}
          </ol>
        </section>

        {/* map */}
        <section className="card flex flex-col items-center px-3 pb-3 pt-3">
          <SriLankaMap cells={cells} selected={sel} onSelect={setSel} height={540} />
          <Legend counts={now.tier_counts} unverified={!now.data_ok} />
        </section>

        {/* district detail */}
        <section className="card flex flex-col gap-3.5 p-5">
          <div className="flex items-start justify-between gap-3">
            <div>
              <div className="kicker">District</div>
              <h2 className="serif text-[26px] font-semibold leading-tight">{area.rdhs}</h2>
            </div>
            <div className="text-right">
              <TierChip tier={area.tier} />
              <div className="mt-1 text-[12px] muted">{TIER_MEANING[area.tier]}</div>
              {area.tier === "Unverified" && <div className="mt-0.5 text-[12px]">Model&apos;s view: <TierChip tier={area.model_tier} size="sm" /></div>}
            </div>
          </div>

          <div className="grid grid-cols-3 gap-3">
            <Stat label="Chance of a surge" value={pct(area.pE)} sub={`Large surge: ${pct(area.pH)}`} />
            <Stat label={`Expected cases, ${fmtRange(now.target_window.start, now.target_window.end)}`} value={`${num(area.lo)}–${num(area.hi)}`} sub={`most likely ${num(area.mu)} (80% range)${area.plan_hi != null ? ` · plan for up to ${num(area.plan_hi)}` : ""}`} />
            <Stat label="Usual level (Elevated)" value={num(area.thrE35)} sub={`High: ${num(area.thrH35)} · 3-week total`} />
          </div>
          {area.next2 && (
            <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1 rounded-xl px-3.5 py-2.5 text-[13px]" style={{ background: "#f4efe4" }}>
              <span className="kicker">Safety net · next 2 weeks</span>
              <span><b className="tnum">{pct(area.next2.pE)}</b> chance above usual</span>
              <span className="muted">expected {num(area.next2.lo)}–{num(area.next2.hi)} cases (usual {num(area.next2.thrE12)}), {fmtRange(area.next2.weeks[0], area.next2.weeks[1])}</span>
            </div>
          )}

          <div>
            <div className="kicker mb-1.5">Why</div>
            <ul className="space-y-1 text-[13.5px]">
              {area.reasons.map((r) => (
                <li key={r} className="flex gap-2"><span style={{ color: "var(--accent)" }}>●</span><span>{r.charAt(0).toUpperCase() + r.slice(1)}</span></li>
              ))}
              {area.rule_layer_fired && <li className="flex gap-2"><span style={{ color: "var(--t-advisory)" }}>●</span>Rule layer: latest published week is above its recent and seasonal limits</li>}
              {area.post_flood_fired && <li className="flex gap-2"><span style={{ color: "var(--t-advisory)" }}>●</span><span>Post-flood trigger: very heavy rain during the paddy cultivation season{area.post_flood?.since ? ` since ${fmtDate(area.post_flood.since)}` : ""} (rain {area.post_flood?.rain_z != null ? `${area.post_flood.rain_z.toFixed(1)} SD` : "far"} above usual) holds this district at Watch for 3 weeks</span></li>}
              {area.field && area.field.state !== "usual" && <li className="flex gap-2"><span style={{ color: "#a0673a" }}>●</span><span>Field conditions: soil {area.field.state === "dry" ? "drier" : area.field.state === "saturated" ? "saturated, much wetter" : "wetter"} than usual for this time of year{area.field.cultivation_window && area.field.state !== "dry" ? ", during the paddy cultivation season (more people working in wet fields)" : ""}. <span className="faint">Context only: it does not change the forecast.</span></span></li>}
            </ul>
          </div>

          <div>
            <div className="mb-1 flex items-baseline justify-between">
              <span className="kicker">Reported cases per week, and what comes next</span>
              <span className="text-[11px] faint">Source: Weekly Epidemiological Report</span>
            </div>
            {detail ? <DistrictChart d={detail} /> : <div className="h-[200px]" />}
          </div>

          <RainWhatIf issue={now.issue_week} rdhs={area.rdhs} />

          {matrix && <OtherDiseasesHere m={matrix} rdhs={area.rdhs} />}

          <div>
            <div className="kicker mb-2">How fresh are the inputs?</div>
            <Freshness inputs={now.inputs} />
          </div>
        </section>
      </div>
    </div>
  );
}

function Stat({ label, value, sub }: { label: string; value: string; sub?: string }) {
  return (
    <div className="rounded-xl px-3 py-2.5" style={{ background: "#f4efe4" }}>
      <div className="text-[11.5px] muted leading-snug">{label}</div>
      <div className="serif tnum mt-0.5 text-[26px] font-semibold leading-none">{value}</div>
      {sub && <div className="mt-1 text-[11.5px] faint">{sub}</div>}
    </div>
  );
}

function Legend({ counts, unverified }: { counts: Record<string, number>; unverified: boolean }) {
  const items = ["Warning", "Advisory", "Watch", "None"];
  return (
    <div className="mt-2 flex flex-wrap justify-center gap-x-4 gap-y-1 text-[12px] muted">
      {items.map((t) => (
        <span key={t} className="flex items-center gap-1.5">
          <span className="inline-block h-3 w-3 rounded-sm" style={{ background: TIER_COLOR[t] }} />
          {t === "None" ? "No alert" : t} <span className="tnum faint">{counts[t] ?? 0}</span>
        </span>
      ))}
      {unverified && (
        <span className="flex items-center gap-1.5">
          <span className="inline-block h-3 w-3 rounded-sm" style={{ background: "repeating-linear-gradient(135deg, #b9ab84 0 2px, #f3ecd8 2px 4px)" }} />
          Unverified
        </span>
      )}
    </div>
  );
}

function DistrictChart({ d }: { d: DistrictResponse }) {
  // weekly history + the unpublished gap + the forecast window (as a per-week band)
  const data = useMemo(() => {
    const rows: { week: string; cases: number | null; elevated: number | null; band: [number, number] | null; mid: number | null; pending: number | null }[] =
      d.history.slice(-44).map((h) => ({ week: h.week, cases: h.cases, elevated: h.elevated_per_week, band: null, mid: null, pending: h.status === "ok" ? null : 0 }));
    const add = (iso: string, days: number) => {
      const t = new Date(iso + "T00:00:00Z");
      t.setUTCDate(t.getUTCDate() + days);
      return t.toISOString().slice(0, 10);
    };
    const a = d.area;
    // issue week and the two gap weeks before the forecast window
    for (let k = 0; k < 6; k++) {
      const wk = add(d.issue_week, 7 * k);
      const inWin = k >= 3;
      rows.push({
        week: wk,
        cases: null,
        elevated: inWin && a.thrE35 !== null ? a.thrE35 / 3 : null,
        band: inWin && a.lo !== null && a.hi !== null ? [a.lo / 3, a.hi / 3] : null,
        mid: inWin && a.mu !== null ? a.mu / 3 : null,
        pending: 0,
      });
    }
    return rows;
  }, [d]);
  const firstPending = data.find((r) => r.pending !== null)?.week;
  const winStart = d.target_window.start;
  const last = data[data.length - 1]?.week;
  return (
    <div className="h-[190px] w-full">
      <ResponsiveContainer>
        <ComposedChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: -18 }}>
          <CartesianGrid vertical={false} stroke="#ece6d9" />
          <XAxis dataKey="week" tickFormatter={(w: string) => fmtDate(w, false)} tick={{ fontSize: 10.5, fill: "#8b867b" }} interval={5} tickLine={false} axisLine={{ stroke: "#d4ccbb" }} />
          <YAxis tick={{ fontSize: 10.5, fill: "#8b867b" }} tickLine={false} axisLine={false} allowDecimals={false} />
          {firstPending && <ReferenceArea x1={firstPending} x2={d.issue_week} fill="#e9e2d2" fillOpacity={0.7} label={{ value: "not published yet", fontSize: 10, fill: "#8b867b", position: "insideTop" }} />}
          <ReferenceArea x1={winStart} x2={last} fill="#e3ebdf" fillOpacity={0.9} label={{ value: "forecast", fontSize: 10, fill: "#2f5d3a", position: "insideTop" }} />
          <Bar dataKey="cases" fill="#6b6559" radius={[2, 2, 0, 0]} maxBarSize={7} name="Reported cases" isAnimationActive={false} />
          <Area dataKey="band" stroke="none" fill="#2f5d3a" fillOpacity={0.3} name="Expected range (per week)" isAnimationActive={false} />
          <Line dataKey="mid" stroke="#2f5d3a" strokeWidth={2} dot={{ r: 2.5, fill: "#2f5d3a" }} name="Most likely (per week)" isAnimationActive={false} connectNulls={false} />
          <Line dataKey="elevated" stroke="#dd7a2c" strokeDasharray="4 3" strokeWidth={1.6} dot={false} name="Usual level (Elevated, per week)" isAnimationActive={false} connectNulls />
          <Tooltip
            contentStyle={{ background: "#fffdf8", border: "1px solid #e4ded1", borderRadius: 10, fontSize: 12 }}
            labelFormatter={(w) => `Week of ${fmtDate(String(w))}`}
            formatter={(v, n) => [Array.isArray(v) ? `${Number(v[0]).toFixed(1)}–${Number(v[1]).toFixed(1)}` : typeof v === "number" ? v.toFixed(1) : String(v), n]}
          />
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  );
}

const SCENARIOS = [50, 150, 200];

function RainWhatIf({ issue, rdhs }: { issue: string; rdhs: string }) {
  const [k, setK] = useState<number | null>(null);
  const [res, setRes] = useState<WhatIfResponse | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => {
    if (k === null) return;
    let live = true;
    v2.whatif(k, issue)
      .then((r) => live && (setRes(r), setErr(null)))
      .catch((e) => live && setErr(String((e as Error).message)));
    return () => {
      live = false;
    };
  }, [k, issue]);
  const row = res?.rain_pct === k ? res.areas.find((a) => a.rdhs === rdhs) : undefined;
  return (
    <div className="rounded-xl px-3.5 py-3" style={{ background: "#f4efe4" }}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="kicker">What if recent rain had been different?</span>
        <div className="seg">
          <button aria-pressed={k === null} onClick={() => (setK(null), setRes(null))}>As observed</button>
          {SCENARIOS.map((x) => (
            <button key={x} aria-pressed={k === x} onClick={() => setK(x)}>{x}%</button>
          ))}
        </div>
      </div>
      {k === null ? (
        <p className="mt-1.5 text-[12.5px] muted">Re-runs the live model with the last 12 weeks of rain scaled up or down, everything else unchanged. It shows how much this outlook rests on rain.</p>
      ) : err ? (
        <p className="mt-1.5 text-[12.5px]" style={{ color: "var(--t-warning)" }}>{err}</p>
      ) : !row ? (
        <p className="mt-1.5 text-[12.5px] muted pulse">Re-running the model…</p>
      ) : (
        <div className="mt-2 flex flex-wrap items-center gap-x-5 gap-y-1 text-[13px]">
          <span>
            Chance of a surge <b className="tnum">{pct(row.base_pE)}</b> → <b className="tnum">{pct(row.pE)}</b>
          </span>
          <span>
            Most likely <b className="tnum">{num(row.base_mu)}</b> → <b className="tnum">{num(row.mu)}</b> cases
          </span>
          <span className="flex items-center gap-1.5">
            <TierChip tier={row.base_tier} size="sm" /> → <TierChip tier={row.tier} size="sm" />
          </span>
          <span className="w-full text-[12px] faint">
            Island-wide, {res!.changed} of 26 districts change tier at {k}% rain (model tiers, before the data-age check).
          </span>
        </div>
      )}
    </div>
  );
}

function OtherDiseasesHere({ m, rdhs }: { m: MatrixResponse; rdhs: string }) {
  const a = m.areas.find((x) => x.rdhs === rdhs);
  if (!a) return null;
  const others = m.diseases.filter((d) => d.key !== "leptospirosis");
  const flagged = others.filter((d) => a.cells[d.key] && a.cells[d.key].tier !== "None");
  const primed = others.filter((d) => a.cells[d.key]?.rain_primed);
  return (
    <div>
      <div className="mb-1.5 flex items-baseline justify-between">
        <span className="kicker">Same district, same data: other diseases</span>
        <Link href={`/diseases?area=${encodeURIComponent(rdhs)}`} className="text-[12px] underline" style={{ color: "var(--accent)" }}>All diseases here</Link>
      </div>
      <div className="flex flex-wrap gap-1.5">
        {flagged.length === 0 && <span className="text-[12.5px] muted">No other disease above its usual level here.</span>}
        {flagged.map((d) => (
          <span key={d.key} className="flex items-center gap-1 rounded-lg border px-2 py-1 text-[12px]" style={{ borderColor: "#e4ded1", background: "#fffdf8" }}>
            {d.label} <TierChip tier={a.cells[d.key].tier} size="sm" />
          </span>
        ))}
        {primed.length > 0 && (
          <span className="w-full text-[12px] muted">Rain-primed: {primed.map((d) => d.label).join(", ")} (rain in their usual lag window is 25%+ above normal)</span>
        )}
      </div>
    </div>
  );
}
