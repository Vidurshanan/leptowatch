"use client";

/* How it works: the whole pipeline as one animated diagram, with a two-minute walkthrough
   that lights it up stage by stage. Live numbers come from the API; offline it falls back to text. */
import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import { fmtDate, v2, type ProofResponse, type SourcesResponse } from "@/lib/v2";

type N = { id: string; step: number; col: number; y: number; h?: number; title: string; sub: string; dashed?: boolean };
type E = { from: string; to: string; route?: "low" | "down" };

const W = 148, COL = 182, X0 = 16;
const NODES: N[] = [
  { id: "wer", step: 1, col: 0, y: 30, title: "Weekly report PDFs", sub: "Epidemiology Unit, MoH" },
  { id: "rain", step: 1, col: 0, y: 118, title: "Rainfall", sub: "ERA5 via Open-Meteo" },
  { id: "soil", step: 1, col: 0, y: 206, title: "Soil moisture", sub: "ERA5-Land, top 7 cm" },
  { id: "fcst", step: 1, col: 0, y: 294, title: "7-day rain forecast", sub: "Open-Meteo forecast" },
  { id: "radar", step: 1, col: 0, y: 382, title: "Sentinel-1 radar", sub: "2 pilot districts only", dashed: true },
  { id: "dl", step: 2, col: 1, y: 74, title: "WER downloader", sub: "archive + polite crawler" },
  { id: "om", step: 2, col: 1, y: 250, title: "Weather fetcher", sub: "26 points, cached" },
  { id: "parse", step: 3, col: 2, y: 74, title: "Parser + audit", sub: "rows must add up" },
  { id: "envqc", step: 3, col: 2, y: 250, title: "Weekly totals", sub: "cross-checked vs CHIRPS" },
  { id: "feat", step: 4, col: 3, y: 140, h: 104, title: "Feature table", sub: "26 areas × every week" },
  { id: "A", step: 5, col: 4, y: 40, title: "A · count model", sub: "negative binomial GLM" },
  { id: "B", step: 5, col: 4, y: 162, title: "B · LightGBM", sub: "counts, ranges, surges" },
  { id: "C", step: 5, col: 4, y: 284, title: "C · rule layer", sub: "EARS C1–C3 checks" },
  { id: "blend", step: 6, col: 5, y: 100, title: "Calibrated blend", sub: "stacking + 80% ranges" },
  { id: "decide", step: 6, col: 5, y: 250, title: "Alert rules", sub: "freshness gate first" },
  { id: "now", step: 7, col: 6, y: 60, title: "This week", sub: "map + reasons" },
  { id: "proof", step: 7, col: 6, y: 180, title: "Proof", sub: "backtest, locked 2025" },
  { id: "dis", step: 7, col: 6, y: 370, title: "Other diseases", sub: "same pipeline" },
];
const EDGES: E[] = [
  { from: "wer", to: "dl" }, { from: "rain", to: "om" }, { from: "soil", to: "om" }, { from: "fcst", to: "om" },
  { from: "dl", to: "parse" }, { from: "om", to: "envqc" },
  { from: "parse", to: "feat" }, { from: "envqc", to: "feat" },
  { from: "feat", to: "A" }, { from: "feat", to: "B" }, { from: "feat", to: "C" },
  { from: "A", to: "blend" }, { from: "B", to: "blend" }, { from: "C", to: "decide" }, { from: "blend", to: "decide", route: "down" },
  { from: "decide", to: "now" }, { from: "blend", to: "proof" }, { from: "parse", to: "dis", route: "low" },
];
const byId = Object.fromEntries(NODES.map((n) => [n.id, n]));
const nx = (n: N) => X0 + n.col * COL;
const nh = (n: N) => n.h ?? 56;

function edgePath(e: E) {
  const a = byId[e.from], b = byId[e.to];
  const x1 = nx(a) + W, y1 = a.y + nh(a) / 2, x2 = nx(b), y2 = b.y + nh(b) / 2;
  if (e.route === "down") {
    const cx = nx(a) + W / 2;
    return `M${cx},${a.y + nh(a)} L${cx},${b.y}`;
  }
  if (e.route === "low") {
    const gx = x1 + 17;
    return `M${x1},${y1} C${gx},${y1} ${gx},${y1} ${gx},${y1 + 24} L${gx},430 Q${gx},452 ${gx + 22},452 L${x2 - 60},452 C${x2 - 20},452 ${x2 - 30},${y2} ${x2},${y2}`;
  }
  const k = Math.max(40, (x2 - x1) / 2);
  return `M${x1},${y1} C${x1 + k},${y1} ${x2 - k},${y2} ${x2},${y2}`;
}

type Step = { title: string; lead: string; facts: (ctx: Ctx) => string[]; show?: { href: string; label: string } };
type Ctx = { src: SourcesResponse | null; proof: ProofResponse | null };

const item = (c: Ctx, k: string) => c.src?.items.find((i) => i.key === k);
const pct = (x?: number | null) => (x == null ? "–" : `${(x * 100).toFixed(1)}%`);

const STEPS: Step[] = [
  {
    title: "Start from nothing",
    lead: "Every Monday LeptoWatch rebuilds its outlook from public sources only. No hand-entered numbers, no private data.",
    facts: () => ["Press Play for the two-minute walkthrough, or use ← → to step.", "Each stage lights up as data reaches it.", "The same code runs live and in the backtest."],
  },
  {
    title: "1 · Sources",
    lead: "Cases come from the Ministry's Weekly Epidemiological Report. Weather comes from global reanalysis, so every district has a value every day.",
    facts: (c) => [
      `Cases: Table 1 of each weekly PDF, 26 RDHS areas${item(c, "cases")?.last_observation ? `, newest week ending ${fmtDate(item(c, "cases")!.last_observation!)}` : ""}.`,
      `Rainfall and soil moisture: ERA5 / ERA5-Land through Open-Meteo, no API key${item(c, "rain")?.last_observation ? `, newest day ${fmtDate(item(c, "rain")!.last_observation!)}` : ""}.`,
      "Radar covers only 2 pilot districts, so it stays out of the national model (dashed).",
    ],
  },
  {
    title: "2 · Collect",
    lead: "Two collectors run on one command. If a source is down, the last good copy is kept and the screen says how old it is.",
    facts: () => [
      "WER: the public PDF archive once, then a polite crawler (robots.txt, delay between requests) for new issues.",
      "Weather: one point inside each of the 26 RDHS, daily since 2016, within Open-Meteo's fair-use limits.",
      "Live in the demo: the Data page's refresh button pulls today's rainfall in about 8 seconds.",
    ],
    show: { href: "/data", label: "Open Data page" },
  },
  {
    title: "3 · Check",
    lead: "Nothing enters the model unchecked. A weekly report is accepted only if the 26 district rows add up to the national row.",
    facts: (c) => {
      const x = c.src?.diseases?.leptospirosis_cross_check_vs_DISC;
      return [
        "Year-to-date columns are checked week to week, and the week is checked against the calendar.",
        x ? `Against the independent DISC dataset: ${pct(x.exact_agreement)} exact, ${pct(x.within_1_case)} within one case (${x.rows_compared.toLocaleString()} rows).`
          : "Against the independent DISC dataset: 95.9% exact, 97.8% within one case.",
        "Rainfall goes in exactly as the model was trained on it (ERA5 at the same points); CHIRPS is an independent cross-check.",
      ];
    },
  },
  {
    title: "4 · Align",
    lead: "Everything is joined by reporting week, using only what was public on each issue date, so the backtest cannot peek.",
    facts: (c) => [
      `${item(c, "cases")?.rows ? item(c, "cases")!.rows!.toLocaleString() : "23,000+"} accepted area-weeks of cases, 26 areas, weekly since late 2006.`,
      "Case history starts 8 weeks back, because that is how late reports are published.",
      "Weather features: rain summed over 1 to 8 weeks, soil moisture, season and district.",
    ],
  },
  {
    title: "5 · Forecast",
    lead: "Three independent detectors look at the same table. Each one only proposes; the alert rules in the next stage decide.",
    facts: (c) => {
      const mae = (pre: string) => c.proof?.models.find((r) => r.model.startsWith(pre))?.mae;
      return [
        "A: pooled negative binomial with lagged rain, soil, case history and season; districts shrink to the national mean.",
        "B: LightGBM with a count head, quantile heads and two surge classifiers (Elevated, High). C: classic outbreak rules (EARS C1–C3).",
        mae("LeptoWatch") != null
          ? `Backtest error per area-week: blend ${mae("LeptoWatch")!.toFixed(2)} cases vs ${mae("B2")?.toFixed(2) ?? "–"} for the published rainfall-only approach and ${mae("B1")?.toFixed(2) ?? "–"} for the seasonal average.`
          : "The blend beats the published rainfall-only approach and the seasonal average in the backtest.",
      ];
    },
    show: { href: "/proof", label: "Open Proof page" },
  },
  {
    title: "6 · Blend and decide",
    lead: "A and B are blended with weights learned only from earlier years, then one ordered rule set turns probabilities into a tier.",
    facts: (c) => {
      const cov = c.proof?.["2019-2024"]?.interval_80_coverage;
      const h1 = c.proof?.h1?.results ? Object.values(c.proof.h1.results)[0] : undefined;
      return [
        `80% ranges are conformal and hold up: ${cov != null ? pct(cov) : "78%"} of outcomes fell inside, 2019–24.`,
        "Rules in order: inputs too old → Unverified; P(High) ≥ 0.70 → Warning; P(Elevated) ≥ 0.60 → Advisory; ≥ 0.40 or a rule hit → Watch.",
        h1 ? `Rain earns its place: it cuts error by ${h1.mae_gain.estimate.toFixed(2)} cases (95% CI ${h1.mae_gain.ci95[0].toFixed(2)} to ${h1.mae_gain.ci95[1].toFixed(2)}).`
           : "Rain earns its place: removing it makes the forecast measurably worse.",
      ];
    },
  },
  {
    title: "7 · Show",
    lead: "The output is one map a district officer can act on, the evidence behind it, and proof that the pipeline is not disease-specific.",
    facts: () => [
      "This week: expected cases for weeks +3 to +5 with a range, a tier and the reasons behind it.",
      "Proof: every number comes from forecasts made before the outcome; 2025 onward is a locked test.",
      "Other diseases: the same parser, map and engine for 8 notifiable diseases.",
    ],
    show: { href: "/", label: "Open This week" },
  },
  {
    title: "The whole system",
    lead: "Public data in, checked, aligned, forecast, decided and shown, every week, with each input's age on screen.",
    facts: () => ["Runs on a laptop with one command, and offline from its saved copy.", "Missing or old data never looks safe: it shows as Unverified.", "Questions welcome."],
  },
];

const STEP_MS = 13000; // 9 steps ≈ 2 minutes

export default function HowPage() {
  const [pos, setPos] = useState({ step: 0, tick: 0, playing: false });
  const { step, tick, playing } = pos;
  const [ctx, setCtx] = useState<Ctx>({ src: null, proof: null });
  const LAST = STEPS.length - 1;

  useEffect(() => {
    v2.sources().then((src) => setCtx((c) => ({ ...c, src }))).catch(() => {});
    v2.proof().then((proof) => setCtx((c) => ({ ...c, proof }))).catch(() => {});
  }, []);

  const setStep = useCallback((s: number) => setPos((p) => ({ ...p, step: s, tick: 0 })), []);
  const go = useCallback((d: number) => setPos((p) => ({ ...p, step: Math.min(LAST, Math.max(0, p.step + d)), tick: 0 })), [LAST]);
  const toggle = useCallback(() => setPos((p) => (p.playing ? { ...p, playing: false }
    : p.step === LAST ? { step: 0, tick: 0, playing: true } : { ...p, playing: true })), [LAST]);

  useEffect(() => {
    if (!playing) return;
    const id = window.setInterval(() => {
      setPos((p) => {
        if (!p.playing) return p;
        if (p.tick + 100 < STEP_MS) return { ...p, tick: p.tick + 100 };
        return p.step >= LAST ? { ...p, tick: 0, playing: false } : { ...p, step: p.step + 1, tick: 0 };
      });
    }, 100);
    return () => window.clearInterval(id);
  }, [playing, LAST]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.target instanceof HTMLInputElement || e.target instanceof HTMLSelectElement) return;
      if (e.key === "ArrowRight") go(1);
      else if (e.key === "ArrowLeft") go(-1);
      else if (e.key === " ") { e.preventDefault(); toggle(); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [go, toggle]);

  const all = step === STEPS.length - 1;
  const state = (s: number) => (all ? "on" : s < step ? "on" : s === step ? "focus" : "dim");
  const cur = STEPS[step];
  const facts = useMemo(() => cur.facts(ctx), [cur, ctx]);
  const elapsed = Math.round((step * STEP_MS + tick) / 1000);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <div className="kicker">How it works</div>
          <h1 className="serif text-[28px] font-semibold leading-tight">From public data to a district alert</h1>
        </div>
        <div className="flex items-center gap-2">
          <button className="btn" onClick={() => go(-1)} disabled={step === 0} aria-label="Previous step">←</button>
          <button className="btn btn-primary" onClick={toggle}>
            {playing ? "Pause" : step === 0 ? "Play walkthrough" : step === STEPS.length - 1 ? "Replay" : "Resume"}
          </button>
          <button className="btn" onClick={() => go(1)} disabled={step === STEPS.length - 1} aria-label="Next step">→</button>
          <span className="tnum faint ml-1 w-12 text-[12px]">{Math.floor(elapsed / 60)}:{String(elapsed % 60).padStart(2, "0")}</span>
        </div>
      </div>

      <div className="card overflow-hidden p-3">
        <svg viewBox="0 0 1272 470" className="block h-auto w-full" role="img" aria-label="LeptoWatch pipeline diagram">
          {["Sources", "Collect", "Check", "Align", "Forecast", "Blend + decide", "Show"].map((t, c) => (
            <text key={t} x={X0 + c * COL + W / 2} y={14} textAnchor="middle" fontSize="11" fontWeight={600} letterSpacing="0.08em"
              fill={!all && step === c + 1 ? "var(--accent)" : "var(--ink-3)"}>{t.toUpperCase()}</text>
          ))}
          {EDGES.map((e, i) => {
            const s = byId[e.to].step;
            const st = state(s);
            const cls = st === "dim" ? "dim" : st === "focus" || all ? "live" : "on";
            const d = edgePath(e);
            return (
              <g key={i}>
                <path d={d} className={`flow-edge ${cls}`} />
                {st !== "dim" && [0, 1, 2].map((k) => (
                  <circle key={k} r={st === "focus" || all ? 3.4 : 2.4} fill={e.to === "dis" ? "var(--t-advisory)" : "var(--accent)"} opacity={st === "on" && !all ? 0.45 : 0.95}>
                    <animateMotion dur={`${e.route ? 4.2 : 2.4}s`} begin={`${(k * (e.route ? 4.2 : 2.4)) / 3}s`} repeatCount="indefinite" path={d} />
                  </circle>
                ))}
              </g>
            );
          })}
          {NODES.map((n) => {
            const st = state(n.step);
            const x = nx(n), h = nh(n);
            return (
              <g key={n.id} className={`flow-node ${st}`} style={{ cursor: "pointer" }} onClick={() => setStep(n.step)}>
                <rect className="box" x={x} y={n.y} width={W} height={h} rx={10} strokeDasharray={n.dashed ? "4 4" : undefined} />
                <text x={x + 12} y={n.y + (h > 56 ? h / 2 - 4 : 23)} fontSize="13" fontWeight={600} fill="var(--ink)">{n.title}</text>
                <text x={x + 12} y={n.y + (h > 56 ? h / 2 + 14 : 41)} fontSize="11" fill="var(--ink-2)">{n.sub}</text>
              </g>
            );
          })}
          {(all || step >= 7) && (
            <text x={X0 + 3 * COL + 20} y={442} fontSize="11" fill="var(--t-advisory)" fontWeight={600}>same parsed reports, any disease</text>
          )}
        </svg>
        <div className="mx-1 mt-1 h-[3px] overflow-hidden rounded-full bg-[#ece6d9]">
          <div className="h-full rounded-full" style={{ width: `${((step + (playing ? tick / STEP_MS : 0)) / (STEPS.length - 1)) * 100}%`, background: "var(--accent)", transition: "width .1s linear" }} />
        </div>
      </div>

      <div key={step} className="card rise grid gap-5 p-5 md:grid-cols-[1.1fr_1.4fr]">
        <div>
          <div className="kicker">Step {step} of {STEPS.length - 1}</div>
          <h2 className="serif mt-1 text-[22px] font-semibold">{cur.title}</h2>
          <p className="muted mt-2 text-[14px] leading-relaxed">{cur.lead}</p>
          {cur.show && <Link href={cur.show.href} className="btn mt-4">{cur.show.label} →</Link>}
        </div>
        <ul className="space-y-2.5 text-[14px] leading-relaxed">
          {facts.map((f, i) => (
            <li key={i} className="flex gap-3">
              <span className="mt-[7px] inline-block h-1.5 w-1.5 flex-none rounded-full" style={{ background: "var(--accent)" }} />
              <span>{f}</span>
            </li>
          ))}
        </ul>
      </div>

      <div className="flex flex-wrap gap-1.5">
        {STEPS.map((s, i) => (
          <button key={i} className="btn h-7 px-3 text-[12px]" aria-pressed={i === step}
            style={i === step ? { background: "var(--accent)", color: "#fff", borderColor: "var(--accent)" } : undefined}
            onClick={() => setStep(i)}>{s.title.replace(/^\d · /, "")}</button>
        ))}
      </div>
    </div>
  );
}
