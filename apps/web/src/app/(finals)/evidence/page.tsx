"use client";

import { useEffect, useMemo, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ComposedChart,
  Line,
  ReferenceArea,
  ReferenceLine,
  ResponsiveContainer,
  Scatter,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { ErrorBox, Loading } from "@/components/finals/states";
import { fmtDate, pct, v2, type EvidenceResponse, type SoilLink, type LagCorr } from "@/lib/v2";

const tip = { background: "#fffdf8", border: "1px solid #e4ded1", borderRadius: 10, fontSize: 12 };
const GREEN = "#2f5d3a";
const SOFT = "#b7c4ad";
const CLAY = "#dd7a2c";
const SAND = "#cfc6b3";

export default function EvidencePage() {
  const [e, setE] = useState<EvidenceResponse | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [area, setArea] = useState<string>("");
  useEffect(() => {
    v2.evidence(area || undefined).then(setE).catch((x) => setErr(String(x.message ?? x)));
  }, [area]);
  if (err) return <ErrorBox msg={err} />;
  if (!e) return <Loading />;

  return (
    <div className="space-y-4">
      <div>
        <div className="kicker">How every number was collected, checked and tested · hover or click anything</div>
        <h1 className="serif mt-1 text-[28px] font-semibold tracking-tight">The evidence, end to end</h1>
      </div>

      <Journey e={e} />

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Funnel e={e} />
        <CoverageTimeline e={e} />
      </div>

      <AsOf e={e} />

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Reliability e={e} />
        <CoverageByYear e={e} />
      </div>

      <RainSoil e={e} area={area} setArea={setArea} />
    </div>
  );
}

// ------------------------------------------------------------------ 1. animated journey of a number
type JNode = { id: string; x: number; y: number; w: number; title: string; sub: string; used: boolean; detail: string };

function Journey({ e }: { e: EvidenceResponse }) {
  const fc = e.feature_coverage;
  const pdfs = e.funnel[0]?.value ?? 0;
  const acc = e.funnel[1]?.value ?? 0;
  const nodes: JNode[] = [
    { id: "wer", x: 20, y: 22, w: 190, title: "Weekly reports (PDF)", sub: `${pdfs.toLocaleString()} issues, 2007 to now`, used: true, detail: "A polite crawler downloads every Weekly Epidemiological Report from the Epidemiology Unit. Our parser reads Table 1 for all diseases at once." },
    { id: "rain", x: 20, y: 102, w: 190, title: "Rainfall (ERA5)", sub: fc.rain ? `in ${pct(fc.rain)} of model rows` : "not downloaded on this server", used: true, detail: "Open-Meteo archive, one point per RDHS, summed to reporting weeks: the same source the model was trained on. The 7-day forecast comes from the Open-Meteo forecast API." },
    { id: "soil", x: 20, y: 182, w: 190, title: "Soil moisture (ERA5-Land)", sub: "collected, tested, context only", used: false, detail: "Downloaded daily for all 26 areas. Tested on top of rainfall on 2007–2024 history: no forecasting gain, so the model does not use it. Wet fields do go with more surges, so it is shown on each district as field conditions. See the soil panel below." },
    { id: "radar", x: 20, y: 262, w: 190, title: "Radar paddy wetness (S1)", sub: "pilot districts, context only", used: false, detail: "Sentinel-1 wetness of paddy land in Kurunegala and Ratnapura. It failed its pre-set pixel check (F1 0.19 vs 0.70), so it is context only." },
    { id: "check", x: 300, y: 62, w: 190, title: "Check", sub: `${acc.toLocaleString()} accepted · ${e.held_for_review ?? 0} held`, used: true, detail: "A report is used only if its 26 district rows add up to the national row. Week numbers, duplicates and year-to-date totals are checked; anything odd goes to a review queue, never silently into the model." },
    { id: "align", x: 300, y: 182, w: 190, title: "Align by week", sub: `cases to t−${e.asof.case_lag_weeks}, weather to t−${e.asof.env_lag_weeks}`, used: true, detail: "Everything is joined by reporting week using only what was public on each issue date. A test rebuilds the table with all later data deleted and checks that nothing changes." },
    { id: "model", x: 580, y: 122, w: 190, title: "Two detectors + blend", sub: "count model and trees, 50/50", used: true, detail: "A negative-binomial count model and a LightGBM model each forecast the 3-week total; their counts and ranges are averaged and their surge probabilities stacked. Ranges are conformally widened to hold 80%." },
    { id: "tier", x: 860, y: 122, w: 190, title: "Tier for each district", sub: "Watch · Advisory · Warning", used: true, detail: "One ordered rule set turns probabilities into tiers. Inputs that are too old turn a district Unverified, treated as Elevated." },
  ];
  const edges: [string, string][] = [["wer", "check"], ["rain", "align"], ["soil", "align"], ["radar", "align"], ["check", "align"], ["align", "model"], ["model", "tier"]];
  const by = Object.fromEntries(nodes.map((n) => [n.id, n]));
  const [sel, setSel] = useState<string>("check");
  const H = 40;
  const path = (a: JNode, b: JNode) => {
    const x1 = a.x + a.w, y1 = a.y + H / 2, x2 = b.x, y2 = b.y + H / 2, mx = (x1 + x2) / 2;
    return `M${x1},${y1} C${mx},${y1} ${mx},${y2} ${x2},${y2}`;
  };
  const cur = by[sel];
  return (
    <section className="card p-5">
      <div className="kicker mb-2">The journey of a number: click any box</div>
      <div className="overflow-x-auto">
        <svg viewBox="0 0 1070 320" className="min-w-[760px] w-full" role="img" aria-label="Data flow from sources to alert tiers">
          {edges.map(([a, b]) => {
            const A = by[a], B = by[b];
            const d = path(A, B);
            const used = A.used && B.used;
            return (
              <g key={a + b}>
                <path d={d} className="flow-edge" style={{ strokeDasharray: used ? undefined : "5 5" }} />
                {[0, 1, 2].map((k) => (
                  <circle key={k} r={used ? 3 : 2.4} fill={used ? GREEN : SAND}>
                    <animateMotion dur={used ? "2.6s" : "3.6s"} begin={`${k * (used ? 0.87 : 1.2)}s`} repeatCount="indefinite" path={d} />
                  </circle>
                ))}
              </g>
            );
          })}
          {nodes.map((n) => (
            <g key={n.id} className={`flow-node ${sel === n.id ? "focus" : ""}`} onClick={() => setSel(n.id)} style={{ cursor: "pointer" }}>
              <rect className="box" x={n.x} y={n.y} width={n.w} height={H + 14} rx={10} style={{ strokeDasharray: n.used ? undefined : "5 4" }} />
              <text x={n.x + 12} y={n.y + 21} fontSize={13} fontWeight={600} fill="var(--ink)">{n.title}</text>
              <text x={n.x + 12} y={n.y + 39} fontSize={11} fill="var(--ink-3)">{n.sub}</text>
            </g>
          ))}
          <g transform="translate(580,262)">
            <line x1={0} y1={8} x2={26} y2={8} className="flow-edge" />
            <text x={34} y={12} fontSize={11} fill="var(--ink-3)">used by the model</text>
            <line x1={160} y1={8} x2={186} y2={8} className="flow-edge" style={{ strokeDasharray: "5 5" }} />
            <text x={194} y={12} fontSize={11} fill="var(--ink-3)">collected and shown, not used</text>
          </g>
        </svg>
      </div>
      <div key={cur.id} className="ev-fade mt-2 rounded-xl px-4 py-3 text-[13px]" style={{ background: "#f4efe4" }}>
        <b>{cur.title}.</b> {cur.detail}
      </div>
    </section>
  );
}

// ------------------------------------------------------------------ 2. funnel
function Funnel({ e }: { e: EvidenceResponse }) {
  const max = Math.max(...e.funnel.map((f) => f.value ?? 0), 1);
  return (
    <section className="card p-5">
      <div className="kicker mb-3">From raw PDFs to scored forecasts</div>
      <ul className="space-y-2.5">
        {e.funnel.map((f, i) => (
          <li key={f.step} className="text-[12.5px]">
            <div className="mb-1 flex justify-between"><span>{f.step}</span><b className="tnum">{(f.value ?? 0).toLocaleString()}</b></div>
            <div className="h-3 rounded-full" style={{ background: "#ece6d9" }}>
              <div className="ev-bar h-full rounded-full" style={{ width: `${Math.max(3, (100 * Math.log10(1 + (f.value ?? 0))) / Math.log10(1 + max))}%`, background: i < 2 ? CLAY : GREEN, animationDelay: `${i * 120}ms` }} />
            </div>
          </li>
        ))}
      </ul>
      {e.cross_check && (
        <p className="mt-3 text-[12.5px] muted">
          Independent check: <b style={{ color: GREEN }}>{pct(e.cross_check.exact_agreement, 1)}</b> of {e.cross_check.rows_compared.toLocaleString()} district-weeks match a separate extraction (DISC, {e.cross_check.period[0].slice(0, 4)}–{e.cross_check.period[1].slice(0, 4)}) exactly; {pct(e.cross_check.within_1_case, 1)} within one case.
        </p>
      )}
      <p className="mt-1 text-[11.5px] faint">Bar lengths on a log scale.</p>
    </section>
  );
}

// ------------------------------------------------------------------ 3. coverage timeline
function CoverageTimeline({ e }: { e: EvidenceResponse }) {
  const y0 = 2006, y1 = 2027;
  const x = (d: string) => ((new Date(d).getTime() - Date.UTC(y0, 0, 1)) / (Date.UTC(y1, 0, 1) - Date.UTC(y0, 0, 1))) * 100;
  const rows = e.coverage.filter((c) => c.key !== "boundaries");
  const [hover, setHover] = useState<string | null>(null);
  return (
    <section className="card p-5">
      <div className="kicker mb-3">How much of each input exists</div>
      <div className="space-y-2.5">
        {rows.map((r, i) => (
          <div key={r.key} className="grid grid-cols-[150px_1fr] items-center gap-3 text-[12.5px]" onMouseEnter={() => setHover(r.key)} onMouseLeave={() => setHover(null)}>
            <span className="truncate">{r.name.replace(" by RDHS", "")}</span>
            <div className="relative h-4 rounded" style={{ background: "#f1ece1" }}>
              {r.start && r.end ? (
                <div className="ev-bar absolute top-0 h-full rounded" title={`${fmtDate(r.start)} – ${fmtDate(r.end)}`}
                  style={{ left: `${x(r.start)}%`, width: `${Math.max(0.8, x(r.end) - x(r.start))}%`, background: r.used_by_model ? GREEN : SAND, opacity: hover && hover !== r.key ? 0.4 : 1, animationDelay: `${i * 100}ms` }} />
              ) : <span className="absolute left-2 top-0 text-[11px] faint leading-4">not downloaded on this machine</span>}
            </div>
          </div>
        ))}
        <div className="grid grid-cols-[150px_1fr] gap-3 text-[10.5px] faint">
          <span />
          <div className="flex justify-between">{[2006, 2010, 2014, 2018, 2022, 2026].map((y) => <span key={y}>{y}</span>)}</div>
        </div>
      </div>
      <div className="mt-2 min-h-[18px] text-[12px] muted">
        {hover ? (() => { const r = rows.find((q) => q.key === hover)!; return r.start ? `${r.name}: ${fmtDate(r.start)} to ${fmtDate(r.end)} · ${r.used_by_model ? "used by the model" : "context only"} · ${r.status}` : `${r.name}: not downloaded yet`; })()
          : <span className="flex gap-4"><span className="flex items-center gap-1.5"><span className="inline-block h-2.5 w-4 rounded-sm" style={{ background: GREEN }} />used by the model</span><span className="flex items-center gap-1.5"><span className="inline-block h-2.5 w-4 rounded-sm" style={{ background: SAND }} />context only</span></span>}
      </div>
    </section>
  );
}

// ------------------------------------------------------------------ 4. the as-of rule, animated
function AsOf({ e }: { e: EvidenceResponse }) {
  const N = 26;
  const L = e.asof.case_lag_weeks;
  const [t, setT] = useState(14);
  const [play, setPlay] = useState(true);
  useEffect(() => {
    if (!play) return;
    const id = window.setInterval(() => setT((v) => (v >= N - 7 ? L + 2 : v + 1)), 900);
    return () => window.clearInterval(id);
  }, [play, L]);
  const cell = (w: number) => {
    if (w === t) return { fill: "var(--ink)", label: "issue" };
    if (w >= t + e.asof.horizon[0] && w <= t + e.asof.horizon[1]) return { fill: "#e3ebdf", label: "forecast" };
    if (w <= t - L) return { fill: GREEN, label: "cases known" };
    if (w < t) return { fill: "#efe2c9", label: "not published yet" };
    return { fill: "#f4efe4", label: "" };
  };
  return (
    <section className="card p-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="kicker">The as-of rule: what a forecast issued in week t is allowed to see</div>
        <div className="flex items-center gap-2">
          <button className="btn" onClick={() => setPlay((p) => !p)}>{play ? "Pause" : "Play"}</button>
          <input type="range" min={L + 2} max={N - 7} value={t} onChange={(ev) => { setPlay(false); setT(Number(ev.target.value)); }} aria-label="Issue week" />
        </div>
      </div>
      <svg viewBox={`0 0 ${N * 40} 92`} className="mt-3 w-full">
        {Array.from({ length: N }, (_, w) => {
          const c = cell(w);
          return (
            <g key={w}>
              <rect x={w * 40 + 2} y={10} width={36} height={30} rx={6} fill={c.fill} style={{ transition: "fill .45s" }} />
              <rect x={w * 40 + 2} y={48} width={36} height={8} rx={3} fill={w <= t - e.asof.env_lag_weeks ? "#9bb58f" : "#efe9dc"} style={{ transition: "fill .45s" }} />
            </g>
          );
        })}
        <text x={t * 40 + 20} y={30} textAnchor="middle" fontSize={11} fill="#fffdf8" fontWeight={600} style={{ transition: "all .45s" }}>t</text>
        <text x={0} y={76} fontSize={11} fill="var(--ink-3)">top row: weekly case reports · bottom strip: rainfall</text>
      </svg>
      <div className="mt-1 flex flex-wrap gap-x-5 gap-y-1 text-[12px] muted">
        <span className="flex items-center gap-1.5"><span className="inline-block h-3 w-3 rounded-sm" style={{ background: GREEN }} />cases published (t−{L} and earlier)</span>
        <span className="flex items-center gap-1.5"><span className="inline-block h-3 w-3 rounded-sm" style={{ background: "#efe2c9" }} />not published yet: estimated, never read</span>
        <span className="flex items-center gap-1.5"><span className="inline-block h-3 w-3 rounded-sm" style={{ background: "#9bb58f" }} />rainfall known (to t−{e.asof.env_lag_weeks})</span>
        <span className="flex items-center gap-1.5"><span className="inline-block h-3 w-3 rounded-sm" style={{ background: "#e3ebdf" }} />forecast window t+{e.asof.horizon[0]} to t+{e.asof.horizon[1]}</span>
      </div>
      <p className="mt-2 text-[12.5px]">Every backtest forecast followed this rule. An automated test rebuilds the whole table with everything after week t deleted and checks that every input is identical (<code className="text-[11.5px]">{e.asof.leakage_test.split("::")[1]}</code>).</p>
    </section>
  );
}

// ------------------------------------------------------------------ 5. calibration
function Reliability({ e }: { e: EvidenceResponse }) {
  const data = e.reliability.map((r) => ({ ...r, ideal: r.predicted }));
  const skill = 1 - e.brier / e.brier_climatology;
  return (
    <section className="card p-5">
      <div className="kicker mb-1">When it says 60%, does it happen about 60% of the time?</div>
      <p className="text-[12.5px] muted">Surge probability (x) against how often a surge followed (y), 2012–2024 out-of-fold. On the dashed line = honest.</p>
      <div className="mt-2 h-[240px]">
        <ResponsiveContainer>
          <ComposedChart data={data} margin={{ top: 8, right: 12, left: -14, bottom: 4 }}>
            <CartesianGrid stroke="#ece6d9" />
            <XAxis type="number" dataKey="predicted" domain={[0, 1]} ticks={[0, 0.2, 0.4, 0.6, 0.8, 1]} tickFormatter={(v: number) => `${Math.round(v * 100)}%`} tick={{ fontSize: 10.5, fill: "#8b867b" }} />
            <YAxis type="number" domain={[0, 1]} ticks={[0, 0.2, 0.4, 0.6, 0.8, 1]} tickFormatter={(v: number) => `${Math.round(v * 100)}%`} tick={{ fontSize: 10.5, fill: "#8b867b" }} />
            <ReferenceLine segment={[{ x: 0, y: 0 }, { x: 1, y: 1 }]} stroke="#a99f8b" strokeDasharray="4 4" />
            <Line dataKey="observed" stroke={GREEN} strokeWidth={2} dot={false} animationDuration={1200} />
            <Scatter dataKey="observed" fill={GREEN} animationDuration={1200} />
            <Tooltip contentStyle={tip} formatter={(v, n) => [pct(Number(v)), n === "observed" ? "surge followed" : String(n)]} labelFormatter={(v) => `forecast ${pct(Number(v))}`} />
          </ComposedChart>
        </ResponsiveContainer>
      </div>
      <p className="text-[12.5px]">Brier score <b className="tnum">{e.brier.toFixed(3)}</b> vs <span className="tnum">{e.brier_climatology.toFixed(3)}</span> for always predicting the average rate: <b style={{ color: GREEN }}>{pct(skill)}</b> better. {data[0] && data[0].observed - data[0].predicted > 0.08 ? `Its lowest forecasts are too low: when it says ${pct(data[0].predicted)}, a surge followed ${pct(data[0].observed)} of the time.` : ""}</p>
    </section>
  );
}

function CoverageByYear({ e }: { e: EvidenceResponse }) {
  return (
    <section className="card p-5">
      <div className="kicker mb-1">Do the 80% ranges hold, year by year?</div>
      <p className="text-[12.5px] muted">Share of outcomes inside the stated 80% range. Green band = target 75–85%.</p>
      <div className="mt-2 h-[240px]">
        <ResponsiveContainer>
          <BarChart data={e.coverage_by_year} margin={{ top: 8, right: 8, left: -14, bottom: 4 }}>
            <CartesianGrid vertical={false} stroke="#ece6d9" />
            <ReferenceArea y1={0.75} y2={0.85} fill="#e3ebdf" fillOpacity={0.9} />
            <XAxis dataKey="year" tick={{ fontSize: 10.5, fill: "#8b867b" }} tickLine={false} />
            <YAxis domain={[0.5, 1]} tickFormatter={(v: number) => `${Math.round(v * 100)}%`} tick={{ fontSize: 10.5, fill: "#8b867b" }} tickLine={false} axisLine={false} />
            <Tooltip contentStyle={tip} formatter={(v) => [pct(Number(v), 1), "inside the range"]} />
            <Bar dataKey="coverage" radius={[4, 4, 0, 0]} animationDuration={1100}>
              {e.coverage_by_year.map((r) => <Cell key={r.year} fill={r.coverage >= 0.75 && r.coverage <= 0.85 ? GREEN : CLAY} />)}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
      <p className="text-[12.5px]">
        {(() => {
          const out = e.coverage_by_year.filter((r) => r.coverage < 0.75 || r.coverage > 0.85);
          return out.length === 0 ? "Every year is inside the target band." : `Outside the target: ${out.map((r) => `${r.year} (${pct(r.coverage)})`).join(", ")}. Too low means the year surprised the model; too high means the ranges were wider than needed.`;
        })()}
      </p>
    </section>
  );
}

// ------------------------------------------------------------------ 6. rain and soil
function lagData(rain?: LagCorr[], soil?: LagCorr[]) {
  return (rain ?? []).map((r, i) => ({ lag: r.lag_weeks, rain: r.r, soil: soil?.[i]?.r ?? null }));
}

function h1Rows(e: EvidenceResponse) {
  const res = e.h1.results ?? {};
  return Object.entries(res).map(([k, r]) => ({
    label: k.startsWith("rain") ? "Rainfall (vs case history only)" : k.startsWith("soil") ? "Soil moisture (on top of rainfall)" : k,
    est: r.mae_gain.estimate, lo: r.mae_gain.ci95[0], hi: r.mae_gain.ci95[1], verdict: r.verdict,
  }));
}

function RainSoil({ e, area, setArea }: { e: EvidenceResponse; area: string; setArea: (a: string) => void }) {
  const [show, setShow] = useState<"both" | "rain" | "soil">("both");
  const lags = useMemo(() => lagData(e.rain_vs_cases, e.soil_vs_cases), [e]);
  const rows = h1Rows(e);
  const soilRow = rows.find((r) => r.label.startsWith("Soil"));
  const maxAbs = Math.max(0.6, ...rows.flatMap((r) => [Math.abs(r.lo), Math.abs(r.hi)]));
  const sx = (v: number) => 50 + (v / maxAbs) * 45;
  return (
    <section className="card p-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="kicker">Rainfall and soil moisture: what they add</div>
        <div className="seg">
          {(["both", "rain", "soil"] as const).map((k) => (
            <button key={k} aria-pressed={show === k} onClick={() => setShow(k)}>{k === "both" ? "Both" : k === "rain" ? "Rainfall" : "Soil moisture"}</button>
          ))}
        </div>
      </div>

      <div className="mt-3 grid grid-cols-1 gap-5 xl:grid-cols-[1.2fr_1fr]">
        <div>
          <div className="mb-1 flex flex-wrap items-center justify-between gap-2 text-[12.5px]">
            <span className="muted">Weekly values against the normal for that week of the year (last two years)</span>
            <select className="btn" value={area} onChange={(ev) => setArea(ev.target.value)} aria-label="Area">
              <option value="">All 26 areas</option>
              {e.areas.map((a) => <option key={a} value={a}>{a}</option>)}
            </select>
          </div>
          {e.env_available && e.series ? (
            <div className="h-[260px]">
              <ResponsiveContainer>
                <ComposedChart data={e.series} margin={{ top: 8, right: 4, left: -14, bottom: 0 }}>
                  <CartesianGrid vertical={false} stroke="#ece6d9" />
                  <XAxis dataKey="week" tickFormatter={(w: string) => fmtDate(w, false)} interval={12} tick={{ fontSize: 10.5, fill: "#8b867b" }} tickLine={false} />
                  <YAxis yAxisId="r" hide={show === "soil"} tick={{ fontSize: 10.5, fill: "#8b867b" }} tickLine={false} axisLine={false} />
                  <YAxis yAxisId="s" orientation="right" hide={show === "rain"} domain={["auto", "auto"]} tick={{ fontSize: 10.5, fill: "#8b867b" }} tickLine={false} axisLine={false} tickFormatter={(v: number) => v.toFixed(2)} />
                  <YAxis yAxisId="c" hide />
                  <Bar yAxisId="c" dataKey="cases" fill="#e0d9ca" maxBarSize={5} name="Reported cases" animationDuration={900} />
                  {show !== "soil" && <Line yAxisId="r" dataKey="rain_mm" stroke={GREEN} dot={false} strokeWidth={1.6} name="Rain (mm/week)" animationDuration={1400} />}
                  {show !== "soil" && <Line yAxisId="r" dataKey="rain_normal" stroke={GREEN} strokeOpacity={0.45} strokeDasharray="4 3" dot={false} name="Normal rain" animationDuration={1400} />}
                  {show !== "rain" && <Line yAxisId="s" dataKey="soil" stroke={CLAY} dot={false} strokeWidth={1.6} name="Soil moisture (m³/m³)" animationDuration={1400} />}
                  {show !== "rain" && <Line yAxisId="s" dataKey="soil_normal" stroke={CLAY} strokeOpacity={0.45} strokeDasharray="4 3" dot={false} name="Normal soil moisture" animationDuration={1400} />}
                  <Tooltip contentStyle={tip} labelFormatter={(w) => `Week of ${fmtDate(String(w))}`} />
                </ComposedChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <p className="mt-6 text-[13px] muted">Rainfall and soil history are not downloaded on this server yet. Run <code>python -m app.live.refresh env-backfill</code>, or press Fetch latest rainfall on Data.</p>
          )}
          <div className="mt-1 text-[11.5px] faint">{e.series_area}</div>
        </div>

        <div className="space-y-4">
          <div>
            <div className="mb-1 text-[12.5px] muted">Correlation with cases k weeks later (anomalies from the seasonal normal, all areas)</div>
            {lags.length ? (
              <div className="h-[150px]">
                <ResponsiveContainer>
                  <BarChart data={lags} margin={{ top: 4, right: 4, left: -22, bottom: 0 }}>
                    <CartesianGrid vertical={false} stroke="#ece6d9" />
                    <XAxis dataKey="lag" tick={{ fontSize: 10.5, fill: "#8b867b" }} tickLine={false} />
                    <YAxis tick={{ fontSize: 10.5, fill: "#8b867b" }} tickLine={false} axisLine={false} tickFormatter={(v: number) => v.toFixed(2)} />
                    <ReferenceLine y={0} stroke="#a99f8b" />
                    <Tooltip contentStyle={tip} labelFormatter={(l) => `${l} weeks later`} formatter={(v, n) => [Number(v).toFixed(3), n === "rain" ? "rainfall" : "soil moisture"]} />
                    {show !== "soil" && <Bar dataKey="rain" fill={GREEN} animationDuration={1000} />}
                    {show !== "rain" && <Bar dataKey="soil" fill={CLAY} animationDuration={1000} />}
                  </BarChart>
                </ResponsiveContainer>
              </div>
            ) : <p className="text-[12.5px] muted">Needs the rainfall and soil history.</p>}
          </div>

          <div>
            <div className="mb-1 text-[12.5px] muted">H1 test: drop in forecast error when the input is added (95% interval, resampled by year)</div>
            {rows.length ? (
              <svg viewBox="0 0 100 34" className="w-full" style={{ height: 30 * rows.length + 30 }} preserveAspectRatio="none">
                <line x1={50} y1={0} x2={50} y2={34} stroke="#a99f8b" strokeWidth={0.3} strokeDasharray="1 1" />
                {rows.map((r, i) => {
                  const y = 8 + i * 13;
                  const col = r.verdict === "helps" ? GREEN : SAND;
                  return (
                    <g key={r.label} className="ev-fade" style={{ animationDelay: `${i * 200}ms` }}>
                      <line x1={sx(r.lo)} x2={sx(r.hi)} y1={y} y2={y} stroke={col} strokeWidth={1.4} />
                      <circle cx={sx(r.est)} cy={y} r={1.6} fill={col} />
                    </g>
                  );
                })}
              </svg>
            ) : <p className="text-[12.5px] muted">Run scripts/h1_ablation.py to add this test.</p>}
            <ul className="space-y-1 text-[12.5px]">
              {rows.map((r) => (
                <li key={r.label} className="flex justify-between gap-2">
                  <span>{r.label}</span>
                  <span className="tnum muted">{r.est >= 0 ? "−" : "+"}{Math.abs(r.est).toFixed(2)} cases ({r.lo.toFixed(2)} to {r.hi.toFixed(2)}) · <b style={{ color: r.verdict === "helps" ? GREEN : "var(--ink-2)" }}>{r.verdict}</b></span>
                </li>
              ))}
            </ul>
          </div>
        </div>
      </div>

      <div className="mt-4 grid grid-cols-1 gap-3 md:grid-cols-3">
        <Note title="Rainfall" color={GREEN}>Used by the model. Adding it lowers the error{rows[0] ? ` by ${rows[0].est.toFixed(2)} cases (95% CI ${rows[0].lo.toFixed(2)} to ${rows[0].hi.toFixed(2)})` : ""}, and it carries about {pct(e.drivers.heads.count?.groups.find((g) => g.group === "Rainfall")?.share ?? 0)} of the tree model&apos;s gain.</Note>
        <Note title="Soil moisture" color={CLAY}>Collected daily for all 26 areas and tested honestly: {soilRow ? `adding it on top of rainfall changes the error by ${soilRow.est >= 0 ? "−" : "+"}${Math.abs(soilRow.est).toFixed(2)} cases (95% CI for the drop ${soilRow.lo.toFixed(2)} to ${soilRow.hi.toFixed(2)}): ${soilRow.verdict}` : "no clear gain on top of rainfall"}. {e.rain_soil_r != null ? `It moves with rain (r = ${e.rain_soil_r.toFixed(2)} week to week), so it adds little new information. ` : ""}It is shown as context and kept ready for a wetter-zone or field-level test.</Note>
        <Note title="Why say so" color="#8b867b">A negative result is evidence too: it tells a health office which data are worth paying for. We committed to reporting H1 either way before testing.</Note>
      </div>
      {e.soil_link && <SoilLinkPanel s={e.soil_link} />}
    </section>
  );
}

const SOIL_LABEL: Record<string, string> = {
  plus_topsoil_0_7cm: "Topsoil moisture 0–7 cm",
  plus_rootzone_7_28cm: "Root-zone moisture 7–28 cm",
  plus_field_saturation: "Field-saturation signals",
};

function SoilLinkPanel({ s }: { s: SoilLink }) {
  const d = s.descriptive;
  const groups: [string, number, number][] = [
    ["Saturated soil", d.saturated.surge_rate, d.saturated.mean_forecast_chance],
    ["Saturated, cultivation season", d.saturated_in_cultivation_window.surge_rate, d.saturated_in_cultivation_window.mean_forecast_chance],
    ["Not saturated", d.saturated.surge_rate_other, d.saturated.mean_forecast_chance_other],
    ["Dry soil", d.dry.surge_rate, d.dry.mean_forecast_chance],
  ];
  return (
    <div className="mt-4 rounded-xl border p-4" style={{ borderColor: "#e4ded1", background: "#fffdf8" }}>
      <div className="kicker mb-1">Soil moisture and leptospirosis: the full test</div>
      <p className="text-[12px] faint">{s.source}. {s.design}. {s.n_forecasts.toLocaleString()} forecasts.</p>
      <div className="mt-3 grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div>
          <div className="mb-1.5 text-[12.5px] font-medium">1. Does soil make the forecast better? (added to cases + rain)</div>
          <ul className="space-y-1 text-[12.5px]">
            {Object.entries(s.results).map(([k, r]) => (
              <li key={k} className="flex justify-between gap-2">
                <span>{SOIL_LABEL[k] ?? k}</span>
                <span className="tnum muted">error {r.mae_without.toFixed(2)} → {r.mae_with.toFixed(2)} ({r.mae_gain.ci95[0].toFixed(2)} to {r.mae_gain.ci95[1].toFixed(2)}) · <b style={{ color: r.verdict === "helps" ? GREEN : "var(--ink-2)" }}>{r.verdict}</b></span>
              </li>
            ))}
          </ul>
        </div>
        <div>
          <div className="mb-1.5 text-[12.5px] font-medium">2. Are wet fields linked to surges? (same forecasts)</div>
          <ul className="space-y-1.5 text-[12.5px]">
            {groups.map(([l, sr, fc]) => (
              <li key={l} className="grid grid-cols-[170px_1fr_165px] items-center gap-2">
                <span>{l}</span>
                <span className="h-2.5 rounded-full" style={{ background: "#ece6d9" }}><span className="ev-bar block h-full rounded-full" style={{ width: `${sr * 100}%`, background: CLAY }} /></span>
                <span className="tnum text-right muted">{pct(sr)} surged · forecast {pct(fc)}</span>
              </li>
            ))}
          </ul>
        </div>
      </div>
      <p className="mt-3 text-[12.5px]">
        <b>What it means:</b> surges followed {pct(d.saturated.surge_rate)} of saturated-soil weeks against {pct(d.saturated.surge_rate_other)} of other weeks, and only {pct(d.dry.surge_rate)} of dry ones, so wet fields and leptospirosis do go together.
        But the forecast already rose in those weeks (average chance {pct(d.saturated.mean_forecast_chance)} vs {pct(d.saturated.mean_forecast_chance_other)}) and was not systematically too low (bias {d.saturated.forecast_bias_log_ci95[0].toFixed(2)} to {d.saturated.forecast_bias_log_ci95[1].toFixed(2)} on a log scale), because rainfall and recent cases already carry that signal.
        So soil is shown on each district as <i>field conditions</i>, an explanation of exposure, and not used as an extra trigger.
      </p>
      <p className="mt-1 text-[11.5px] faint">{s.saturation_rule}.</p>
    </div>
  );
}

function Note({ title, color, children }: { title: string; color: string; children: React.ReactNode }) {
  return (
    <div className="rounded-xl px-3.5 py-3 text-[12.5px]" style={{ background: "#f4efe4", borderLeft: `3px solid ${color}` }}>
      <div className="mb-0.5 font-semibold" style={{ color }}>{title}</div>
      {children}
    </div>
  );
}
