"use client";

/* Forecast Simulator (v16): one district, three modes.
   Past week replay = out-of-fold forecasts from before 2025 beside what happened (the locked 2025+ test is never shown here).
   Latest forecast  = the live outlook with the +1..+5 week-by-week fan.
   What-if rain     = the live models re-run with recent rain scaled: a what-if, not a model prediction. */
import { useEffect, useMemo, useState } from "react";
import { Area, Bar, CartesianGrid, ComposedChart, Line, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ErrorBox, Loading } from "@/components/finals/states";
import { TierChip } from "@/components/finals/tier-chip";
import { fmtDate, fmtRange, num, pct, v2, type NowResponse, type SimCase, type SimHistory, type SimLatest, type SimWeek, type SimWhatIf } from "@/lib/v2";

type Mode = "history" | "latest" | "whatif";
const MODES: [Mode, string][] = [["history", "Past week replay"], ["latest", "Latest forecast"], ["whatif", "What-if rain"]];
const RAIN_STEPS = [0, 25, 50, 75, 100, 125, 150, 200, 250, 300];

function addDays(iso: string, days: number) {
  const t = new Date(iso + "T00:00:00Z");
  t.setUTCDate(t.getUTCDate() + days);
  return t.toISOString().slice(0, 10);
}

export default function SimulatorPage() {
  const [now, setNow] = useState<NowResponse | null>(null);
  const [rdhs, setRdhs] = useState<string>("Kegalle");
  const [mode, setMode] = useState<Mode>("history");
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => {
    v2.now().then(setNow).catch((e) => setErr(String(e.message ?? e)));
  }, []);
  if (err) return <ErrorBox msg={err} />;
  if (!now) return <Loading />;
  const names = now.areas.map((a) => a.rdhs).sort();
  return (
    <div className="mx-auto max-w-[1100px] space-y-4">
      <section className="card p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="kicker">Forecast Simulator</div>
            <div className="serif text-[22px] font-semibold leading-tight">Step through what LeptoWatch would have said, and what happened</div>
          </div>
          <select className="rounded-lg border bg-white px-3 py-1.5 text-[13.5px]" value={rdhs} onChange={(e) => setRdhs(e.target.value)} aria-label="District">
            {names.map((n) => <option key={n}>{n}</option>)}
          </select>
        </div>
        <div className="mt-3 seg" role="tablist">
          {MODES.map(([k, l]) => (
            <a key={k} role="tab" href="#" aria-current={mode === k ? "page" : undefined} onClick={(e) => { e.preventDefault(); setMode(k); }}>{l}</a>
          ))}
        </div>
      </section>
      {mode === "history" && <History key={rdhs} rdhs={rdhs} />}
      {mode === "latest" && <Latest key={rdhs} rdhs={rdhs} />}
      {mode === "whatif" && <WhatIf key={rdhs} rdhs={rdhs} />}
    </div>
  );
}

// ---------------------------------------------------------------- chart shared by all modes
type Row = { week: string; past: number | null; next: number | null; band: [number, number] | null; mid: number | null; win: [number, number] | null; alt: number | null };

function SimChart({ issue, cases, fan, window, alt, nextLabel }: {
  issue: string; cases: SimCase[]; fan: SimWeek[]; window?: { lo: number | null; hi: number | null; start: string } | null; alt?: SimWeek[]; nextLabel?: string;
}) {
  const data = useMemo(() => {
    const m = new Map<string, Row>();
    const row = (w: string) => m.get(w) ?? (m.set(w, { week: w, past: null, next: null, band: null, mid: null, win: null, alt: null }), m.get(w)!);
    cases.forEach((c) => { const r = row(c.week); if (c.week <= issue) r.past = c.cases; else r.next = c.cases; });
    for (let k = 1; k <= 6; k++) row(addDays(issue, 7 * k));
    fan.forEach((f) => { const r = row(f.week); r.mid = f.mu; r.band = f.lo != null && f.hi != null ? [f.lo, f.hi] : null; if (f.actual != null && r.next == null) r.next = f.actual; });
    (alt ?? []).forEach((f) => { row(f.week).alt = f.mu; });
    if (window && window.lo != null && window.hi != null) for (let k = 0; k < 3; k++) row(addDays(window.start, 7 * k)).win = [window.lo / 3, window.hi / 3];
    return [...m.values()].sort((a, b) => a.week.localeCompare(b.week));
  }, [issue, cases, fan, window, alt]);
  return (
    <div className="h-[260px] w-full">
      <ResponsiveContainer>
        <ComposedChart data={data} margin={{ top: 10, right: 10, bottom: 0, left: -16 }}>
          <CartesianGrid vertical={false} stroke="#ece6d9" />
          <XAxis dataKey="week" tickFormatter={(w: string) => fmtDate(w, false)} tick={{ fontSize: 10.5, fill: "#8b867b" }} interval={3} tickLine={false} axisLine={{ stroke: "#d4ccbb" }} />
          <YAxis tick={{ fontSize: 10.5, fill: "#8b867b" }} tickLine={false} axisLine={false} allowDecimals={false} />
          <ReferenceLine x={issue} stroke="#545049" strokeDasharray="3 3" label={{ value: "issue week", fontSize: 10, fill: "#545049", position: "insideTopLeft" }} />
          <Area dataKey="win" stroke="none" fill="#dd7a2c" fillOpacity={0.16} name="3–6 week outlook (per week)" isAnimationActive={false} />
          <Area dataKey="band" stroke="none" fill="#2f5d3a" fillOpacity={0.24} name="Week-by-week 80% range" isAnimationActive={false} />
          <Bar dataKey="past" fill="#6b6559" radius={[2, 2, 0, 0]} maxBarSize={8} name="Reported cases" isAnimationActive={false} />
          <Bar dataKey="next" fill="#b9ab84" radius={[2, 2, 0, 0]} maxBarSize={8} name={nextLabel ?? "What happened next"} isAnimationActive={false} />
          <Line dataKey="mid" stroke="#2f5d3a" strokeWidth={2} dot={{ r: 2.5, fill: "#2f5d3a" }} name="Week-by-week most likely" isAnimationActive={false} connectNulls={false} />
          {alt && <Line dataKey="alt" stroke="#8b867b" strokeDasharray="4 3" strokeWidth={1.6} dot={false} name="As observed" isAnimationActive={false} connectNulls={false} />}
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

function Legend({ items }: { items: [string, string, boolean?][] }) {
  return (
    <div className="mt-1 flex flex-wrap gap-x-4 gap-y-1 text-[11.5px] muted">
      {items.map(([c, l, dashed]) => (
        <span key={l} className="flex items-center gap-1.5">
          <span style={{ width: 12, height: dashed ? 0 : 8, borderTop: dashed ? `2px dashed ${c}` : undefined, background: dashed ? undefined : c, borderRadius: 2, display: "inline-block" }} />{l}
        </span>
      ))}
    </div>
  );
}

function Stat({ label, value, sub }: { label: string; value: React.ReactNode; sub?: string }) {
  return (
    <div>
      <div className="text-[11.5px] faint">{label}</div>
      <div className="text-[17px] font-semibold tnum">{value}</div>
      {sub && <div className="text-[11.5px] muted">{sub}</div>}
    </div>
  );
}

// ---------------------------------------------------------------- past week replay (pre-2025, out-of-fold)
function History({ rdhs }: { rdhs: string }) {
  const [first, setFirst] = useState<SimHistory | null>(null);
  const [issue, setIssue] = useState<string | null>(null);
  const [d, setD] = useState<SimHistory | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => {
    v2.simHistory(rdhs, "2024-10-05").then((r) => { setFirst(r); setD(r); setIssue(r.issue_week); }).catch((e) => setErr(String(e.message ?? e)));
  }, [rdhs]);
  useEffect(() => {
    if (!issue || d?.issue_week === issue) return;
    let live = true;
    const id = setTimeout(() => v2.simHistory(rdhs, issue).then((r) => live && setD(r)).catch((e) => live && setErr(String(e.message ?? e))), 120);
    return () => { live = false; clearTimeout(id); };
  }, [issue, rdhs, d?.issue_week]);
  const weeks = useMemo(() => {
    if (!first) return [] as string[];
    const out: string[] = [];
    for (let w = first.weeks_available.first; w <= first.weeks_available.last; w = addDays(w, 7)) out.push(w);
    return out;
  }, [first]);
  if (err) return <ErrorBox msg={err} />;
  if (!d || !issue) return <Loading />;
  const idx = Math.max(0, weeks.indexOf(issue));
  const o = d.outlook;
  return (
    <section className="card space-y-3 p-5">
      <div className="flex flex-wrap items-center gap-3">
        <span className="kicker">Issue week</span>
        <button className="btn" onClick={() => setIssue(weeks[Math.max(0, idx - 1)])} aria-label="Previous week">‹</button>
        <input type="range" min={0} max={weeks.length - 1} value={idx} onChange={(e) => setIssue(weeks[Number(e.target.value)])} className="min-w-[220px] flex-1 accent-[#2f5d3a]" aria-label="Issue week" />
        <button className="btn" onClick={() => setIssue(weeks[Math.min(weeks.length - 1, idx + 1)])} aria-label="Next week">›</button>
        <b className="tnum">{fmtDate(issue)}</b>
      </div>
      <div className="grid grid-cols-2 gap-4 sm:grid-cols-5">
        <Stat label="Alert issued" value={<TierChip tier={o.tier} size="sm" />} />
        <Stat label="Chance of a surge" value={pct(o.pE)} sub={o.surge == null ? "outcome not known" : o.surge ? "a surge did happen" : "no surge happened"} />
        <Stat label={`Expected cases, ${fmtRange(d.target_window.start, d.target_window.end)}`} value={`${num(o.lo)}–${num(o.hi)}`} sub={`most likely ${num(o.mu)}`} />
        <Stat label="What happened" value={o.actual == null ? "–" : `${num(o.actual)} cases`} sub={o.inside_range == null ? "" : o.inside_range ? "inside the 80% range" : "outside the 80% range"} />
        <Stat label="Adaptive (ACI) range" value={o.lo_aci == null ? "–" : `${num(o.lo_aci)}–${num(o.hi_aci)}`} sub="backtest only, not live" />
      </div>
      <SimChart issue={d.issue_week} cases={d.cases} fan={d.weekly} window={{ lo: o.lo, hi: o.hi, start: d.target_window.start }} />
      <Legend items={[["#6b6559", "Reported before the issue week"], ["#b9ab84", "What happened next"], ["#2f5d3a", "Week-by-week forecast (+1 to +5)"], ["#dd7a2c", "3–6 week outlook, per week"]]} />
      <p className="text-[12px] faint">{d.note} Replay covers {fmtDate(d.weeks_available.first)} to {fmtDate(d.weeks_available.last)}; the week-by-week line starts in 2013.</p>
    </section>
  );
}

// ---------------------------------------------------------------- latest forecast
function Latest({ rdhs }: { rdhs: string }) {
  const [d, setD] = useState<SimLatest | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => { v2.simLatest(rdhs).then(setD).catch((e) => setErr(String(e.message ?? e))); }, [rdhs]);
  if (err) return <ErrorBox msg={err} />;
  if (!d) return <Loading />;
  const o = d.outlook;
  return (
    <section className="card space-y-3 p-5">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <span className="kicker">Live forecast, issued {fmtDate(d.issue_week)}</span>
        <span className="text-[11.5px] faint">Model trained to {fmtDate(d.model.trained_through)} · {d.model.status}</span>
      </div>
      {!d.data_ok && <p className="rounded-lg px-3 py-2 text-[12.5px]" style={{ background: "#f4efe4" }}>Inputs too old to verify ({d.problems.join("; ")}): the published tier is Unverified; the model&apos;s own tier is shown below.</p>}
      <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
        <Stat label="Model tier" value={<TierChip tier={o.model_tier} size="sm" />} sub={o.rule} />
        <Stat label="Chance of a surge" value={pct(o.pE)} />
        <Stat label={`Expected cases, ${fmtRange(d.target_window.start, d.target_window.end)}`} value={`${num(o.lo)}–${num(o.hi)}`} sub={`most likely ${num(o.mu)}`} />
        <Stat label="Next 2 weeks (safety net)" value={d.next2 ? `${num(d.next2.lo)}–${num(d.next2.hi)}` : "–"} sub={d.next2 ? `chance above usual ${pct(d.next2.pE)}` : "not available"} />
      </div>
      <SimChart issue={d.issue_week} cases={d.cases} fan={d.weekly} window={{ lo: o.lo, hi: o.hi, start: d.target_window.start }} />
      <Legend items={[["#6b6559", "Reported cases"], ["#2f5d3a", "Week-by-week forecast (+1 to +5)"], ["#dd7a2c", "3–6 week outlook, per week"]]} />
      <WeekTable fan={d.weekly} />
      <p className="text-[12px] faint">{d.weekly_note ?? "Week-by-week models are not installed on this server."} Cases are published about 9 weeks late, so the weeks right after the issue week are also forecasts.</p>
    </section>
  );
}

function WeekTable({ fan, alt }: { fan: SimWeek[]; alt?: SimWeek[] }) {
  if (!fan.length) return null;
  return (
    <table className="w-full text-[12.5px]">
      <thead><tr className="faint text-left"><th className="py-1 font-normal">Week ahead</th><th className="font-normal">Week of</th>{alt && <th className="text-right font-normal">As observed</th>}<th className="text-right font-normal">Most likely</th><th className="text-right font-normal">80% range</th></tr></thead>
      <tbody>
        {fan.map((f, i) => (
          <tr key={f.h} className="border-t" style={{ borderColor: "#eee7da" }}>
            <td className="py-1">+{f.h}</td><td>{fmtDate(f.week)}</td>
            {alt && <td className="text-right tnum">{num(alt[i]?.mu, 1)}</td>}
            <td className="text-right tnum">{num(f.mu, 1)}</td><td className="text-right tnum">{num(f.lo, 1)}–{num(f.hi, 1)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

// ---------------------------------------------------------------- what-if rain
function WhatIf({ rdhs }: { rdhs: string }) {
  const [k, setK] = useState(150);
  const [d, setD] = useState<SimWhatIf | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => {
    let live = true;
    const id = setTimeout(() => v2.simWhatIf(rdhs, k).then((r) => live && (setD(r), setErr(null))).catch((e) => live && setErr(String(e.message ?? e))), 150);
    return () => { live = false; clearTimeout(id); };
  }, [rdhs, k]);
  const o = d?.outlook;
  return (
    <section className="card space-y-3 p-5">
      <div className="rounded-lg px-3 py-2 text-[13px] font-medium" style={{ background: "#fbecd9", color: "#7a3d12" }}>
        What-if, not a model prediction. Recent rainfall is changed by hand to see how much the outlook rests on rain.
      </div>
      <div className="flex flex-wrap items-center gap-3">
        <span className="kicker">Recent rain (last 12 weeks + 7-day forecast)</span>
        <input type="range" min={0} max={RAIN_STEPS.length - 1} value={RAIN_STEPS.indexOf(k)} onChange={(e) => setK(RAIN_STEPS[Number(e.target.value)])} className="min-w-[220px] flex-1 accent-[#2f5d3a]" aria-label="Rain scale" />
        <b className="tnum">{k}% of observed</b>
      </div>
      {err ? <ErrorBox msg={err} /> : !d || !o || d.rain_pct !== k ? <p className="text-[12.5px] muted pulse">Re-running the models…</p> : (
        <>
          <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
            <Stat label="Model tier" value={<span className="flex items-center gap-1.5"><TierChip tier={o.base_tier} size="sm" /> → <TierChip tier={o.tier} size="sm" /></span>} />
            <Stat label="Chance of a surge" value={`${pct(o.base_pE)} → ${pct(o.pE)}`} />
            <Stat label="Most likely, 3–6 weeks" value={`${num(o.base_mu)} → ${num(o.mu)}`} />
            <Stat label="Island-wide" value={`${d.island.changed} of 26`} sub="districts change tier" />
          </div>
          <SimChart issue={d.issue_week} cases={[]} fan={d.weekly} alt={d.weekly_as_observed} />
          <Legend items={[["#2f5d3a", `Week-by-week at ${k}% rain`], ["#8b867b", "As observed", true]]} />
          <WeekTable fan={d.weekly} alt={d.weekly_as_observed} />
          <p className="text-[12px] faint">{d.note} Case history, season and district stay as observed. Rain is about a ninth of what the week-by-week models use (season, district and case history carry the rest), so it moves them much less than the 3–6 week outlook.</p>
        </>
      )}
    </section>
  );
}
