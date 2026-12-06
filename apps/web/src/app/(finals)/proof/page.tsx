"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import {
  Area,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ComposedChart,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { SriLankaMap, type MapCell } from "@/components/finals/sri-lanka-map";
import { ErrorBox, Loading } from "@/components/finals/states";
import { TIER_COLOR } from "@/components/finals/tiers";
import { fmtDate, num, pct, v2, type ProofResponse, type ReplayResponse } from "@/lib/v2";

const YEARS = [2024, 2023, 2022, 2021, 2020, 2019, 2018];
const tooltipStyle = { background: "#fffdf8", border: "1px solid #e4ded1", borderRadius: 10, fontSize: 12 };

export default function ProofPage() {
  const [proof, setProof] = useState<ProofResponse | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => {
    v2.proof().then(setProof).catch((e) => setErr(String(e.message ?? e)));
  }, []);
  if (err) return <ErrorBox msg={err} />;
  if (!proof) return <Loading />;

  const mae = Object.fromEntries(proof.models.map((m) => [m.model, m.mae]));
  const blend = mae["LeptoWatch blend"];
  const b2 = mae["B2 rainfall-only model (published approach)"];
  const b1 = mae["B1 seasonal average"];
  const p = proof["2019-2024"];

  return (
    <div className="space-y-4">
      <div>
        <div className="kicker">Backtest · every forecast made only with data available at the time · 2025+ locked</div>
        <h1 className="serif mt-1 text-[28px] font-semibold tracking-tight">Would it have worked? We replayed 13 years.</h1>
      </div>

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Kpi big={`${Math.round((1 - blend / b2) * 100)}% lower error`} label="than the rainfall-only model used in published Sri Lankan studies" sub={`MAE ${blend.toFixed(2)} vs ${b2.toFixed(2)} cases, 13,329 forecasts`} />
        <Kpi big={`${Math.round((1 - blend / b1) * 100)}% lower error`} label="than planning from the seasonal average (what offices do today)" sub={`MAE ${blend.toFixed(2)} vs ${b1.toFixed(2)} cases`} />
        <Kpi big={pct(p["Watch or higher"].recall)} label="of surge weeks flagged at Watch or above, 3 to 5 weeks ahead (2019–2024)" sub={`${pct(p["Watch or higher"].precision)} of alerts were followed by a real surge`} />
        <Kpi big={pct(p.interval_80_coverage)} label="of outcomes fell inside the stated 80% range" sub="target 75–85%: the uncertainty is honest" />
      </div>

      <Replay />

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <section className="card p-5">
          <div className="kicker mb-2">Error by model (lower is better)</div>
          <div className="h-[220px]">
            <ResponsiveContainer>
              <BarChart data={[...proof.models].sort((a, b) => a.mae - b.mae)} layout="vertical" margin={{ left: 10, right: 30 }}>
                <XAxis type="number" hide domain={[0, "dataMax"]} />
                <YAxis type="category" dataKey="model" width={170} tick={{ fontSize: 11.5, fill: "#545049" }} tickLine={false} axisLine={false} />
                <Tooltip contentStyle={tooltipStyle} formatter={(v) => [`${Number(v).toFixed(2)} cases`, "Mean absolute error"]} />
                <Bar dataKey="mae" radius={[0, 4, 4, 0]} isAnimationActive={false} label={{ position: "right", fontSize: 11, fill: "#545049", formatter: (v: unknown) => Number(v).toFixed(2) }}>
                  {[...proof.models].sort((a, b) => a.mae - b.mae).map((m) => (
                    <Cell key={m.model} fill={m.model === "LeptoWatch blend" ? "#2f5d3a" : "#cfc6b3"} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
          <div className="text-[11.5px] faint">Total cases over weeks +3 to +5, per district, 2012–2024, out-of-fold.</div>
        </section>

        <section className="card p-5">
          <div className="kicker mb-2">Hypothesis H1: does the environment add skill?</div>
          {proof.h1.status === "done" && proof.h1.results ? (
            <div className="space-y-3 text-[13px]">
              {Object.entries(proof.h1.results).map(([k, r]) => (
                <div key={k}>
                  <div className="font-medium">{k.charAt(0).toUpperCase() + k.slice(1)}</div>
                  <div className="muted">
                    MAE {r.mae_without.toFixed(2)} → {r.mae_with.toFixed(2)} (gain {r.mae_gain.estimate.toFixed(2)}, 95% CI {r.mae_gain.ci95[0].toFixed(2)} to {r.mae_gain.ci95[1].toFixed(2)})
                  </div>
                  <span className="chip mt-1" style={{ background: r.verdict === "helps" ? "var(--accent-soft)" : "#efe9dc", color: r.verdict === "helps" ? "var(--accent)" : "var(--ink-2)" }}>{r.verdict}</span>
                </div>
              ))}
              <div className="text-[11.5px] faint">{proof.h1.design}</div>
            </div>
          ) : (
            <div className="space-y-2 text-[13px]">
              <p>The test is built and runs in minutes: the same model refitted week by week with and without each input, scored on identical weeks, with confidence intervals from resampling whole years.</p>
              <p className="muted">{proof.h1.note}</p>
              <p className="text-[12px] faint">A negative result will be reported as plainly as a positive one.</p>
            </div>
          )}
        </section>

        <section className="card p-5">
          <div className="kicker mb-2">What it does not know, and how it says so</div>
          <ul className="space-y-2 text-[13px]">
            <li><b>Old inputs → Unverified.</b> If case reports are over 63 days old or rainfall over 10 days old, every district is hatched and treated as Elevated. Missing data never looks safe.</li>
            <li><b>Ranges, not points.</b> Every forecast carries an 80% range that covered {pct(p.interval_80_coverage)} of outcomes.</li>
            <li><b>Reasons need evidence.</b> A reason is only shown if the input behind it has data this week.</li>
            <li><b>Locked test.</b> 2025 onwards was never used for building or tuning; it is scored once.</li>
            <li><b>Reported cases.</b> It forecasts what the Ministry will record, not true infections.</li>
          </ul>
        </section>
      </div>
    </div>
  );
}

function Kpi({ big, label, sub }: { big: string; label: string; sub: string }) {
  return (
    <div className="card px-4 py-3.5">
      <div className="serif tnum text-[30px] font-semibold leading-none" style={{ color: "var(--accent)" }}>{big}</div>
      <div className="mt-1.5 text-[13px] leading-snug">{label}</div>
      <div className="mt-1 text-[11.5px] faint">{sub}</div>
    </div>
  );
}

function Replay() {
  const [year, setYear] = useState(2023);
  const [data, setData] = useState<ReplayResponse | null>(null);
  const [i, setI] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [sel, setSel] = useState("Ratnapura");
  const timer = useRef<ReturnType<typeof setInterval> | null>(null);

  useEffect(() => {
    v2.replay(year).then((d) => {
      setData(d);
      // start just before the steepest national rise in surges, so pressing Play tells the story
      let best = 0, rise = -1;
      d.weeks.forEach((w, k) => {
        const end = d.weeks[Math.min(k + 6, d.weeks.length - 1)];
        if (w.n_known < 20 || end.n_known < 20) return;      // only where outcomes are known
        const later = end.n_surge - w.n_surge;
        if (later > rise) { rise = later; best = k; }
      });
      setI(Math.max(0, best - 3));
    });
  }, [year]);

  useEffect(() => {
    if (!playing || !data) return;
    timer.current = setInterval(() => setI((k) => (k + 1 >= data.weeks.length ? (setPlaying(false), k) : k + 1)), 650);
    return () => { if (timer.current) clearInterval(timer.current); };
  }, [playing, data]);

  const ready = data !== null && data.year === year;
  const week = ready ? data?.weeks[i] : undefined;
  const cells = useMemo(() => {
    const out: Record<string, MapCell> = {};
    if (!week) return out;
    Object.entries(week.areas).forEach(([a, v]) => {
      out[a] = { fill: TIER_COLOR[v.tier] ?? TIER_COLOR.None, ring: v.surge === true, title: `${a}: ${v.tier}, P(surge) ${pct(v.pE)}; actual ${num(v.actual)} vs usual ${num(v.thrE35)}` };
    });
    return out;
  }, [week]);

  const national = useMemo(() => data?.weeks.map((w) => ({ week: w.issue_week, alert: w.n_alert, surge: w.n_known >= 13 ? w.n_surge : null })) ?? [], [data]);
  const district = useMemo(
    () => data?.weeks.map((w) => {
      const a = w.areas[sel];
      return { week: w.issue_week, actual: a?.actual ?? null, band: a?.lo != null && a?.hi != null ? [a.lo, a.hi] : null, mu: a?.mu ?? null, thr: a?.thrE35 ?? null, tier: a?.tier };
    }) ?? [],
    [data, sel],
  );

  const caught = week ? Object.values(week.areas).filter((a) => a.surge && a.tier !== "None").length : 0;
  const add = (iso: string, d: number) => { const t = new Date(iso + "T00:00:00Z"); t.setUTCDate(t.getUTCDate() + d); return t.toISOString().slice(0, 10); };

  return (
    <section className="card p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="kicker">Alert replay</div>
          <h2 className="serif text-[22px] font-semibold">When would LeptoWatch have warned in {year}?</h2>
        </div>
        <div className="flex items-center gap-2">
          <select value={year} onChange={(e) => setYear(Number(e.target.value))}>
            {YEARS.map((y) => <option key={y} value={y}>{y}{y === 2024 ? " · record year" : ""}</option>)}
          </select>
          <button className="btn btn-primary" onClick={() => setPlaying((p) => !p)} disabled={!ready}>{playing ? "Pause" : "Play"}</button>
        </div>
      </div>
      {!ready || !data || !week ? <div className="h-[420px] pulse muted pt-10 text-center">Loading replay…</div> : (
        <div className="mt-3 grid grid-cols-1 gap-5 lg:grid-cols-[300px_1fr]">
          <div className="flex flex-col items-center">
            <SriLankaMap cells={cells} selected={sel} onSelect={setSel} height={400} />
            <div className="mt-1 text-center text-[11.5px] muted">Colour = alert issued · <b style={{ color: "var(--ink)" }}>dark outline</b> = surge actually happened</div>
          </div>
          <div className="flex min-w-0 flex-col gap-3">
            <input type="range" min={0} max={data.weeks.length - 1} value={i} onChange={(e) => { setPlaying(false); setI(Number(e.target.value)); }} />
            <div className="flex flex-wrap gap-x-6 gap-y-1 text-[13.5px]">
              <span>Issued <b>{fmtDate(week.issue_week)}</b> for {fmtDate(add(week.issue_week, 21), false)}–{fmtDate(add(week.issue_week, 41))}</span>
              <span><b className="tnum">{week.n_alert}</b> districts on alert</span>
              {week.n_known >= 13 ? (
                <>
                  <span><b className="tnum">{week.n_surge}</b> surged</span>
                  <span><b className="tnum">{caught}</b> of those were flagged in advance</span>
                </>
              ) : (
                <span className="muted">outcome unknown: reports for those weeks failed our checks</span>
              )}
            </div>
            <div className="h-[150px]">
              <ResponsiveContainer>
                <ComposedChart data={national} margin={{ top: 6, right: 8, left: -24, bottom: 0 }}>
                  <CartesianGrid vertical={false} stroke="#ece6d9" />
                  <XAxis dataKey="week" tickFormatter={(w: string) => fmtDate(w, false)} tick={{ fontSize: 10.5, fill: "#8b867b" }} interval={6} tickLine={false} />
                  <YAxis tick={{ fontSize: 10.5, fill: "#8b867b" }} tickLine={false} axisLine={false} domain={[0, 26]} />
                  <Bar dataKey="surge" fill="#cfc6b3" name="Districts that surged" maxBarSize={8} isAnimationActive={false} />
                  <Line dataKey="alert" stroke="#2f5d3a" strokeWidth={2} dot={false} name="Districts on alert (issued 3 weeks earlier)" isAnimationActive={false} />
                  <ReferenceLine x={week.issue_week} stroke="#1f1d19" strokeWidth={1.2} />
                  <Tooltip contentStyle={tooltipStyle} labelFormatter={(w) => `Issued ${fmtDate(String(w))}`} />
                </ComposedChart>
              </ResponsiveContainer>
            </div>
            <div>
              <div className="mb-1 flex items-baseline justify-between">
                <span className="kicker">{sel}: forecast range vs what was reported (3-week totals)</span>
                <span className="text-[11px] faint">click a district on the map</span>
              </div>
              <div className="h-[170px]">
                <ResponsiveContainer>
                  <ComposedChart data={district} margin={{ top: 6, right: 8, left: -18, bottom: 0 }}>
                    <CartesianGrid vertical={false} stroke="#ece6d9" />
                    <XAxis dataKey="week" tickFormatter={(w: string) => fmtDate(w, false)} tick={{ fontSize: 10.5, fill: "#8b867b" }} interval={6} tickLine={false} />
                    <YAxis tick={{ fontSize: 10.5, fill: "#8b867b" }} tickLine={false} axisLine={false} />
                    <Area dataKey="band" stroke="none" fill="#2f5d3a" fillOpacity={0.18} name="80% forecast range" isAnimationActive={false} />
                    <Line dataKey="mu" stroke="#2f5d3a" strokeWidth={1.5} dot={false} name="Forecast" isAnimationActive={false} />
                    <Line dataKey="actual" stroke="#1f1d19" strokeWidth={2} dot={false} name="Reported" isAnimationActive={false} />
                    <Line dataKey="thr" stroke="#dd7a2c" strokeDasharray="4 3" strokeWidth={1.4} dot={false} name="Usual level (Elevated)" isAnimationActive={false} />
                    <ReferenceLine x={week.issue_week} stroke="#1f1d19" strokeWidth={1} />
                    <Tooltip contentStyle={tooltipStyle} labelFormatter={(w) => `Issued ${fmtDate(String(w))}`} formatter={(v, n) => [Array.isArray(v) ? `${Number(v[0]).toFixed(0)}–${Number(v[1]).toFixed(0)}` : Number(v).toFixed(0), n]} />
                  </ComposedChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
