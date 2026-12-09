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
import { fmtDate, num, pct, v2, type DriversResponse, type EvaluationResponse, type MitigationsResponse, type ProofResponse, type ReplayResponse, type LockedResponse, type Experiments } from "@/lib/v2";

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
            <li><b>Old inputs → Unverified.</b> If case reports are older than the Ministry’s usual publication delay plus two weeks or rainfall is over 10 days old, every district is hatched and treated as Elevated. Missing data never looks safe.</li>
            <li><b>Ranges, not points.</b> Every forecast carries an 80% range that covered {pct(p.interval_80_coverage)} of outcomes.</li>
            <li><b>Reasons need evidence.</b> A reason is only shown if the input behind it has data this week.</li>
            <li><b>Locked test.</b> 2025 onwards was never used for building or tuning; it is scored once.</li>
            <li><b>Reported cases.</b> It forecasts what the Ministry will record, not true infections.</li>
          </ul>
        </section>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-[1.3fr_1fr]">
        <Targets proof={proof} blend={blend} b2={b2} />
        <Drivers />
      </div>

      <LockedTest />
      <Evaluation />
      <V16Backtests />
      <Mitigations />
    </div>
  );
}

function LockedTest() {
  const [l, setL] = useState<LockedResponse | null>(null);
  useEffect(() => { v2.locked().then(setL).catch(() => setL(null)); }, []);
  if (!l) return null;
  if (l.status !== "done" || !l.results) {
    return (
      <section className="card p-5 text-[13px]">
        <div className="kicker mb-1">Locked test: 2025 onwards</div>
        <p className="muted">Not run yet. The frozen models will be scored once on weeks they never saw; the result is shown here whatever it is.</p>
      </section>
    );
  }
  const r = l.results;
  const g = (x: { estimate: number; ci95: [number, number] }) => `${x.estimate >= 0 ? "" : "−"}${Math.abs(x.estimate).toFixed(2)} (95% CI ${x.ci95[0].toFixed(2)} to ${x.ci95[1].toFixed(2)})`;
  const cells: [string, string, string][] = [
    ["Error vs rainfall-only model (B2)", `MAE ${r.mae.LeptoWatch.toFixed(2)} vs ${r.mae.B2.toFixed(2)}`, `gain ${g(r.mae_gain_vs.B2)}`],
    ["Error vs seasonal average (B1)", `MAE ${r.mae.LeptoWatch.toFixed(2)} vs ${r.mae.B1.toFixed(2)}`, `gain ${g(r.mae_gain_vs.B1)}`],
    ["Whole forecast range (WIS)", `${r.wis.LeptoWatch.toFixed(2)} vs B2 ${r.wis.B2.toFixed(2)}`, `gain ${g(r.wis_gain_vs_B2)}`],
    ["80% range covered", pct(r.coverage_80, 1), "target 75–85%"],
    ["Surge probability (Brier, lower better)", r.brier.LeptoWatch.toFixed(3), `climatology ${r.brier.climatology.toFixed(3)} · B2 ${r.brier.B2.toFixed(3)}`],
    ["Tiers in use: surge weeks flagged", pct(r.tiers_in_use.recall, 1), `${pct(r.tiers_in_use.precision)} right · ${r.tiers_in_use.false_alarms_per_area_year} false alarms / district-yr`],
    ["Surges flagged by onset", r.tiers_in_use.caught_by_onset != null ? pct(r.tiers_in_use.caught_by_onset) : "–", `${r.tiers_in_use.episodes ?? "–"} surges · alerts were on almost continuously, so lead time is not informative here`],
  ];
  if (r.horizon12) cells.push(["Safety net, weeks +1 to +2", `MAE ${r.horizon12.mae.toFixed(2)}`, `last year ${r.horizon12.mae_B0.toFixed(2)} · seasonal ${r.horizon12.mae_B1.toFixed(2)} · range covered ${pct(r.horizon12.coverage_80)}`]);
  return (
    <section className="card p-5" style={{ borderColor: "#cfdcc9" }}>
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <div className="kicker">Locked test: weeks the models never saw, scored once</div>
        <span className="text-[11.5px] faint">run {l.run_at?.replace("T", " ").slice(0, 16)} · commit {l.git_commit?.slice(0, 7)} · predictions SHA-256 {l.sha256?.predictions?.slice(0, 12)}…</span>
      </div>
      <p className="mt-1 text-[12.5px] muted">Issue weeks {fmtDate(r.period.issue_from)} to {fmtDate(r.period.issue_to)}: {r.period.issue_weeks} weeks × 26 districts, {r.period.forecasts.toLocaleString()} forecasts, {r.period.surge_weeks} surge weeks. Live models exactly as deployed (trained to Dec 2024), no refitting, thresholds unchanged.</p>
      <table className="mt-2 w-full text-[12.5px]">
        <tbody>
          {cells.map(([a, b, c]) => (
            <tr key={a} className="border-t first:border-t-0"><td className="py-1.5 pr-3">{a}</td><td className="py-1.5 pr-3 tnum font-semibold">{b}</td><td className="py-1.5 muted">{c}</td></tr>
          ))}
        </tbody>
      </table>
      {(() => {
        const tot = Object.values(r.tier_counts).reduce((a, b) => a + b, 0) || 1;
        const alertShare = 1 - (r.tier_counts["None"] ?? 0) / tot;
        return (
          <p className="mt-2 rounded-lg px-3 py-2 text-[12.5px]" style={{ background: "#fbf3df", color: "#6b4a12" }}>
            <b>Read this honestly:</b> {pct(r.period.surge_rate)} of district-weeks in this period were above the usual level (2012–24: 44%; 2019–24: 57%), and an alert was issued on {alertShare > 0.995 ? "nearly all" : pct(alertShare)} of them. Alerts were right {pct(r.tiers_in_use.precision)} of the time, about the share of surge weeks, so in a year this high the tiers add little beyond &quot;everywhere is elevated&quot;. The evidence here is in the counts and ranges: the interval score beats B2 clearly, the error is lower than B2 but the interval crosses zero, and the surge probability beats climatology but not B2 (Brier {r.brier.LeptoWatch.toFixed(3)} vs {r.brier.B2.toFixed(3)}).
          </p>
        );
      })()}
      <div className="mt-3 grid grid-cols-3 gap-2 text-[12px]">
        {Object.entries(r.by_zone).map(([z, v]) => (
          <div key={z} className="rounded-lg px-3 py-2" style={{ background: "#f4efe4" }}>
            <div className="font-semibold capitalize">{z} zone</div>
            <div className="muted">MAE {v.mae.toFixed(2)} (B2 {v.mae_B2.toFixed(2)}) · range {pct(v.coverage_80)} · flagged {pct(v.recall)}, {pct(v.precision)} right</div>
          </div>
        ))}
      </div>
      <p className="mt-2 text-[11.5px] faint">One period of about 18 months is one outcome, not a guarantee: the 2012–2024 backtest above remains the larger evidence. Hashes of the script, models, feature table and predictions are stored in data/staging/locked_test/LOCKED_TEST_DONE.json; the script refuses to run a second time.</p>
    </section>
  );
}

function Evaluation() {
  const [ev, setEv] = useState<EvaluationResponse | null>(null);
  const [showMiss, setShowMiss] = useState(false);
  useEffect(() => {
    v2.evaluation().then(setEv).catch(() => setEv(null));
  }, []);
  if (!ev || ev.status !== "done" || !ev.detectors || !ev.by_zone || !ev.abstention || !ev.miss_log) return null;
  const det = ev.detectors["2019-2024"];
  const h = ev.horizon12?.results;
  const ab = ev.abstention;
  const stale = ab.five_weeks_staler_case_data?.A;
  const rad = ev.detector_D_radar_pilot;
  return (
    <section className="card p-5">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <div className="kicker">The proposal&apos;s evaluation plan, measured</div>
        <div className="text-[11.5px] faint">{ev.scope}</div>
      </div>
      <div className="mt-3 grid grid-cols-1 gap-4 xl:grid-cols-2">
        <div>
          <div className="mb-1.5 text-[12.5px] font-medium">Each detector alone and together (2019–24, Watch or higher)</div>
          <table className="w-full text-[12px]">
            <thead><tr className="faint text-left"><th className="py-1 font-normal">Detector</th><th className="text-right font-normal">Catches</th><th className="text-right font-normal">Right</th><th className="text-right font-normal">False alarms / district-yr</th><th className="text-right font-normal">Surges flagged by onset</th></tr></thead>
            <tbody>
              {Object.entries(det).map(([k, r]) => (
                <tr key={k} className="border-t" style={{ fontWeight: k.startsWith("Tiers in use") ? 600 : 400 }}>
                  <td className="py-1 pr-2">{k}</td><td className="text-right tnum">{pct(r.recall)}</td><td className="text-right tnum">{pct(r.precision)}</td>
                  <td className="text-right tnum">{r.false_alarms_per_area_year}</td><td className="text-right tnum">{r.caught_by_onset != null ? pct(r.caught_by_onset) : "–"}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {rad && <p className="mt-1.5 text-[11.5px] faint">Radar post-flood trigger, pilot districts {rad.districts.join(" and ")} ({rad.years}): fired {rad.weeks_fired} of {rad.weeks} weeks, {pct(rad.alone.precision)} of those were surge weeks; adding it moves recall from {pct(rad.tiers.recall)} to {pct(rad.tiers_plus_radar_D.recall)}. Nationally, D uses a pre-set heavy-rain rule in cultivation weeks (rain ≥ 2 SD above usual), because radar covers only the pilots.</p>}
        </div>
        <div>
          <div className="mb-1.5 text-[12.5px] font-medium">Wet, intermediate and dry zones</div>
          <table className="w-full text-[12px]">
            <thead><tr className="faint text-left"><th className="py-1 font-normal">Zone</th><th className="text-right font-normal">Error (B2)</th><th className="text-right font-normal">80% range</th><th className="text-right font-normal">Brier</th><th className="text-right font-normal">Watch catches / right</th></tr></thead>
            <tbody>
              {Object.entries(ev.by_zone).map(([z, r]) => (
                <tr key={z} className="border-t"><td className="py-1 capitalize">{z} ({r.districts})</td><td className="text-right tnum">{r.mae.toFixed(2)} ({r.mae_B2.toFixed(2)})</td><td className="text-right tnum">{pct(r.coverage_80)}</td><td className="text-right tnum">{r.brier.toFixed(3)}</td><td className="text-right tnum">{pct(r.watch_2019_2024.recall)} / {pct(r.watch_2019_2024.precision)}</td></tr>
              ))}
            </tbody>
          </table>
          <div className="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-2 text-[12px]">
            {h && (
              <div className="rounded-xl px-3 py-2.5" style={{ background: "#f4efe4" }}>
                <div className="font-medium">Safety net: weeks +1 to +2</div>
                <div className="muted">Error {h.mae["LeptoWatch +1-2"].toFixed(2)} vs {h.mae["B1 seasonal average"].toFixed(2)} seasonal average and {h.mae["B0 same weeks last year"].toFixed(2)} last year; 80% range covered {pct(h.interval_80_coverage)}; Brier {h.brier.toFixed(3)} vs {h.brier_climatology.toFixed(3)} climatology. {h.n.toLocaleString()} forecasts.</div>
              </div>
            )}
            <div className="rounded-xl px-3 py-2.5" style={{ background: "#f4efe4" }}>
              <div className="font-medium">Does abstaining help?</div>
              <div className="muted">{stale ? `Same weeks, case data 5 weeks staler: error ${stale.mae_fresh.toFixed(2)} → ${stale.mae_5w_staler.toFixed(2)}, so stale inputs do cost accuracy. ` : ""}Weeks with the two newest reports missing ({ab.weeks_unverified}) had lower raw error ({ab.mae_unverified.toFixed(2)} vs {ab.mae_forecast.toFixed(2)}) because gaps happen in low-count districts; we report that confound rather than hide it.</div>
            </div>
          </div>
          {ev.coverage_by_horizon && <p className="mt-2 text-[11.5px] faint">80% range coverage by horizon: {Object.entries(ev.coverage_by_horizon).map(([k, v]) => `${k} weeks ${pct(v)}`).join(" · ")}. Districts outside 70–90%: {Object.keys(ev.coverage_by_district_outside_70_90 ?? {}).join(", ") || "none"}.</p>}
        </div>
      </div>
      <div className="mt-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="text-[12.5px] font-medium">Miss log: every surge not flagged by its onset (2013–24): {ev.miss_log.missed} of {ev.miss_log.episodes} episodes; {ev.miss_log.caught_late_within_3_weeks} were caught late</div>
          <button className="btn" onClick={() => setShowMiss((x) => !x)}>{showMiss ? "Hide the list" : "Show every miss"}</button>
        </div>
        <ul className="mt-2 space-y-1 text-[12px]">
          {Object.entries(ev.miss_log.by_cause).map(([c, n]) => (
            <li key={c} className="grid grid-cols-[44px_1fr] gap-2"><span className="tnum text-right font-medium">{n}</span><span className="muted">{c}</span></li>
          ))}
        </ul>
        {showMiss && (
          <div className="mt-2 max-h-[320px] overflow-y-auto rounded-xl border" style={{ borderColor: "#e4ded1" }}>
            <table className="w-full text-[11.5px]">
              <thead className="sticky top-0" style={{ background: "#fffdf8" }}><tr className="faint text-left"><th className="px-2 py-1 font-normal">Week</th><th className="font-normal">District</th><th className="text-right font-normal">Cases / level</th><th className="text-right font-normal">Max chance</th><th className="px-2 font-normal">Cause</th></tr></thead>
              <tbody>
                {(ev.miss_log_rows ?? []).map((r) => (
                  <tr key={`${r.rdhs}-${r.onset_issue_week}`} className="border-t"><td className="px-2 py-0.5 tnum">{r.onset_issue_week}</td><td>{r.rdhs}</td><td className="text-right tnum">{r.actual_3wk} / {r.surge_level}</td><td className="text-right tnum">{typeof r.max_probability_before_onset === "number" ? pct(r.max_probability_before_onset) : "–"}</td><td className="px-2">{r.cause}{r.caught_late_within_3_weeks ? " · caught late" : ""}</td></tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </section>
  );
}

function V16Backtests() {
  const [x, setX] = useState<Experiments | null>(null);
  useEffect(() => {
    v2.experiments().then(setX).catch(() => setX(null));
  }, []);
  if (!x || (!x.weekly && !x.aci)) return null;
  const w = x.weekly?.results;
  const a = x.aci?.results;
  return (
    <section className="card p-5">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <div className="kicker">Week-by-week forecasts and adaptive ranges (backtests, before 2025 only)</div>
        <div className="text-[11.5px] faint">Out-of-fold 2013–2024; the 2025+ locked test is not used</div>
      </div>
      <div className="mt-3 grid grid-cols-1 gap-4 xl:grid-cols-2">
        {w && (
          <div>
            <div className="mb-1.5 text-[12.5px] font-medium">Cases in each single week ahead, 2019–24 (average error, lower is better)</div>
            <table className="w-full text-[12px]">
              <thead><tr className="faint text-left"><th className="py-1 font-normal">Week ahead</th><th className="text-right font-normal">LeptoWatch</th><th className="text-right font-normal">Seasonal average</th><th className="text-right font-normal">Same week last year</th><th className="text-right font-normal">80% range covered</th></tr></thead>
              <tbody>
                {Object.entries(w).map(([h, r]) => (
                  <tr key={h} className="border-t"><td className="py-1">{h}</td><td className="text-right tnum font-medium">{r["2019-2024"].mae.toFixed(2)}</td><td className="text-right tnum">{r["2019-2024"].mae_B1_seasonal.toFixed(2)}</td><td className="text-right tnum">{r["2019-2024"].mae_B0_last_year.toFixed(2)}</td><td className="text-right tnum">{pct(r.coverage80_2019_2024)}</td></tr>
                ))}
              </tbody>
            </table>
            <p className="mt-1.5 text-[11.5px] faint">One model per week ahead (case history, rainfall, season, district). Shown in the Forecast Simulator; the alert tiers still come from the frozen 3–6 week model.</p>
          </div>
        )}
        {a && (
          <div>
            <div className="mb-1.5 text-[12.5px] font-medium">80% ranges: fixed vs adaptive (ACI), 2013–24</div>
            <table className="w-full text-[12px]">
              <thead><tr className="faint text-left"><th className="py-1 font-normal">Method</th><th className="text-right font-normal">Covered</th><th className="text-right font-normal">Districts 70–90%</th><th className="text-right font-normal">Worst district</th><th className="text-right font-normal">Avg width</th></tr></thead>
              <tbody>
                {Object.entries(a).map(([k, r]) => (
                  <tr key={k} className="border-t" style={{ fontWeight: k.startsWith("static") ? 600 : 400 }}><td className="py-1 pr-2">{k}</td><td className="text-right tnum">{pct(r["2013-2024"].coverage, 1)}</td><td className="text-right tnum">{r["2013-2024"].districts_70_90} / 26</td><td className="text-right tnum">{pct(r["2013-2024"].district_min)}</td><td className="text-right tnum">{r["2013-2024"].mean_width.toFixed(1)}</td></tr>
                ))}
              </tbody>
            </table>
            <p className="mt-1.5 text-[11.5px] faint">ACI widens or narrows the range as misses come in, with feedback {x.aci?.feedback_delay_weeks} weeks late as it would be live. Backtest only: the live ranges stay as frozen.</p>
          </div>
        )}
      </div>
    </section>
  );
}

type MStatus = "measured" | "mitigated" | "open";
const MCOL: Record<MStatus, { bg: string; fg: string }> = {
  measured: { bg: "var(--accent-soft)", fg: "var(--accent)" },
  mitigated: { bg: "#fbf3df", fg: "#8a5a12" },
  open: { bg: "#efe9dc", fg: "var(--ink-2)" },
};

function Mitigations() {
  const [m, setM] = useState<MitigationsResponse | null>(null);
  useEffect(() => {
    v2.mitigations().then(setM).catch(() => setM(null));
  }, []);
  if (!m) return null;
  if (m.status !== "done" || !m.wis || !m.matched_recall || !m.watch || !m.tail || !m.stale) {
    return <section className="card p-5 text-[13px]"><div className="kicker mb-1">Weak spots and what we did about them</div><p className="muted">{m.note}</p></section>;
  }
  const w = m.wis, mr = m.matched_recall, wa = m.watch, t = m.tail, st = m.stale;
  const bl = w.rows.find((r) => r.model === "LeptoWatch blend")!;
  const b2 = w.rows.find((r) => r.model.startsWith("B2"))!;
  const all = mr["2012-2024"], recent = mr["2019-2024"];
  const top5 = wa.queue_top_k.find((k) => k.top_k === 5)?.precision ?? 0;
  const cards: { title: string; status: MStatus; found: React.ReactNode; did: React.ReactNode }[] = [
    {
      title: "Is the whole forecast range good, not just the middle?",
      status: "measured",
      found: <>Weighted interval score (lower is better): <b>{bl.wis.toFixed(2)}</b> vs {b2.wis.toFixed(2)} for the rainfall-only model, {pct(w.blend_vs.B2.relative)} better (95% CI of the gain {w.blend_vs.B2.gain_ci95[0].toFixed(2)} to {w.blend_vs.B2.gain_ci95[1].toFixed(2)}); {pct(w.blend_vs.B1.relative)} better than the seasonal average.</>,
      did: <>Scored every forecast&apos;s full set of quantiles on the same {w.n.toLocaleString()} weeks.</>,
    },
    {
      title: "Fewer false alarms than the rainfall-only model?",
      status: "measured",
      found: <>At the same recall ({pct(all.recall)}), 2012–24: <b>{pct(all.false_alarm_reduction_vs_B2)} fewer false alarms</b> (95% CI {pct(all.false_alarm_reduction_vs_B2_ci95[0])} to {pct(all.false_alarm_reduction_vs_B2_ci95[1])}). In 2019–24 the gap shrinks to {pct(recent.false_alarm_reduction_vs_B2)} ({pct(recent.false_alarm_reduction_vs_B2_ci95[0])} to {pct(recent.false_alarm_reduction_vs_B2_ci95[1])}).</>,
      did: <>Gave each baseline its own threshold so it catches exactly as many surges as LeptoWatch, then counted false alarms.</>,
    },
    {
      title: "Watch raises many alerts",
      status: "mitigated",
      found: <>Watch: {pct(wa.curve[0].recall)} recall, {pct(wa.curve[0].precision)} precision against a {pct(wa.base_rate)} base rate. {pct(wa.false_alarms_near_miss.share_at_least_half_of_surge_level)} of its false alarms still had at least half the surge level of cases. Recalibrating the probabilities did not help (Brier {wa.recalibration_tried.brier_raw} → {wa.recalibration_tried.brier_recalibrated}).</>,
      did: <>The Response desk ranks districts: the <b>top 5 each week were right {pct(top5)}</b> of the time. Act on Advisory ({pct(wa.curve[wa.curve.length - 1].precision)}) or the top of the queue; Watch stays the sensitive early tier.</>,
    },
    {
      title: "The biggest weeks are under-predicted",
      status: "mitigated",
      found: <>In the top 10% of weeks (≥{t.top_decile_cut} cases) the forecast averaged {t.mean_forecast_top} against {t.mean_actual_top}. Two fixes tried on earlier years only: a recalibrated mean made overall error worse (MAE {t.recalibrated_mean.mae_before} → {t.recalibrated_mean.mae_after}); level-based widening gave a small gain ({pct(t.level_conformal_upper.cover_top_before)} → {pct(t.level_conformal_upper.cover_top_after)} of big weeks covered).</>,
      did: <>The alert still flagged <b>{pct(t.flagged_watch_or_higher_top)} of those weeks</b> (vs {pct(t.flagged_watch_or_higher_all)} of all weeks). Each district now shows a <b>“plan for up to”</b> number (97.5% level) that covered {pct(t.upper_975_covers_top)} of the biggest weeks.</>,
    },
    {
      title: "How bad is it when data arrive late?",
      status: "measured",
      found: <>With case data 5 weeks staler than usual, error rises only from {st.B.mae_fresh.toFixed(2)} to {st.B.mae_5w_staler.toFixed(2)} and ranking skill (AUC) from {st.B.auc_fresh} to {st.B.auc_5w_staler}.</>,
      did: <>Beyond the measured publication lag plus two weeks the district turns Unverified and is treated as Elevated, so late data can only make it more cautious.</>,
    },
    {
      title: "Not fixable before the finals",
      status: "open",
      found: <>No Regional Epidemiologist has used it yet. The radar paddy index failed its pixel check (F1 0.19 vs 0.70).</>,
      did: <>The Response desk logs every decision and outcome, so the first weeks of real use become the user study. Radar stays context only, never a trigger.</>,
    },
  ];
  return (
    <section className="card p-5">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <div className="kicker">Weak spots: what we measured and what we did</div>
        <div className="text-[11.5px] faint">{m.scope}</div>
      </div>
      <div className="mt-3 grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3">
        {cards.map((c) => (
          <div key={c.title} className="rounded-xl border p-3.5 text-[12.5px]" style={{ borderColor: "#e4ded1", background: "#fffdf8" }}>
            <div className="flex items-start justify-between gap-2">
              <div className="font-medium text-[13.5px] leading-snug">{c.title}</div>
              <span className="chip shrink-0" style={{ background: MCOL[c.status].bg, color: MCOL[c.status].fg }}>{c.status}</span>
            </div>
            <p className="mt-1.5 muted leading-snug">{c.found}</p>
            <p className="mt-1.5 leading-snug"><span className="font-medium">What we did: </span>{c.did}</p>
          </div>
        ))}
      </div>
      <div className="mt-3">
        <div className="kicker mb-1.5">Watch sensitivity options (2019–24, same forecasts)</div>
        <table className="w-full text-[12px]">
          <thead><tr className="faint text-left"><th className="py-1 font-normal">Rule</th><th className="font-normal text-right">Catches</th><th className="font-normal text-right">Right</th><th className="font-normal text-right">False alarms / district-year</th></tr></thead>
          <tbody>
            {[...wa.curve, wa.persistence].map((r) => (
              <tr key={r.option} className="border-t"><td className="py-1">{r.option}</td><td className="text-right tnum">{pct(r.recall)}</td><td className="text-right tnum">{pct(r.precision)}</td><td className="text-right tnum">{r.false_alarms_per_area_year}</td></tr>
            ))}
          </tbody>
        </table>
        <div className="mt-1 text-[11.5px] faint">Thresholds were fixed before testing and are not changed for the finals; an office can choose a stricter Watch from this table.</div>
      </div>
    </section>
  );
}

type Verdict = "met" | "close" | "not met" | "pending";
const VCOL: Record<Verdict, { bg: string; fg: string }> = {
  met: { bg: "var(--accent-soft)", fg: "var(--accent)" },
  close: { bg: "#fbf3df", fg: "#8a5a12" },
  "not met": { bg: "#f6e3dc", fg: "#9b3b1e" },
  pending: { bg: "#efe9dc", fg: "var(--ink-2)" },
};

function Targets({ proof, blend, b2 }: { proof: ProofResponse; blend: number; b2: number }) {
  const p = proof["2019-2024"];
  const w = p["Watch or higher"];
  const [lk, setLk] = useState<LockedResponse | null>(null);
  useEffect(() => { v2.locked().then(setLk).catch(() => setLk(null)); }, []);
  const rain = proof.h1.status === "done" ? proof.h1.results?.rainfall ?? Object.values(proof.h1.results ?? {})[0] : undefined;
  const rows: { target: string; result: string; v: Verdict }[] = [
    { target: "Beat the rainfall-only model (B2) on error at weeks +3 to +5", result: `MAE ${blend.toFixed(2)} vs ${b2.toFixed(2)} (${Math.round((1 - blend / b2) * 100)}% lower)`, v: blend < b2 ? "met" : "not met" },
    { target: "Watch catches at least 90% of surge weeks, false alarms reported", result: `${pct(w.recall, 1)} recall · ${w.false_alarms_per_area_year} false alarms per district-year (2019–24)`, v: w.recall >= 0.9 ? "met" : w.recall >= 0.85 ? "close" : "not met" },
    { target: "Warning at least 3 weeks before a surge", result: p.median_lead_weeks != null ? `median ${p.median_lead_weeks} weeks before the surge window; ${pct(p.episodes_flagged_by_onset)} of ${p.surge_episodes} surges flagged by onset` : "–", v: p.median_lead_weeks != null && p.median_lead_weeks >= 3 ? "met" : "pending" },
    { target: "80% ranges cover 75–85% of outcomes", result: `${pct(p.interval_80_coverage, 1)} covered`, v: p.interval_80_coverage >= 0.75 && p.interval_80_coverage <= 0.85 ? "met" : "not met" },
    { target: "H1: environment adds skill beyond case history", result: rain ? `rainfall: gain ${rain.mae_gain.estimate.toFixed(2)} (95% CI ${rain.mae_gain.ci95[0].toFixed(2)} to ${rain.mae_gain.ci95[1].toFixed(2)})` : "run scripts/h1_ablation.py", v: rain ? (rain.verdict === "helps" ? "met" : "not met") : "pending" },
    { target: "Weighted interval score better than B2", result: "3.88 vs 4.07 (95% CI of the gain 0.14 to 0.26), 2012–24", v: "met" },
    { target: "Forecasts at +1 to +2 weeks as well as +3 to +5", result: "+1–2 MAE 4.96 vs 6.11 seasonal and 6.50 last year; 80% range covered 80%", v: "met" },
    { target: "Locked test on 2025+ weeks, run once", result: lk?.status === "done" && lk.results ? `MAE ${lk.results.mae.LeptoWatch.toFixed(2)} vs B2 ${lk.results.mae.B2.toFixed(2)} (CI crosses 0); WIS clearly better; alerts on nearly every week in a very high year` : "not run yet", v: lk?.status === "done" && lk.results ? (lk.results.mae_gain_vs.B2.ci95[0] > 0 ? "met" : lk.results.mae.LeptoWatch < lk.results.mae.B2 ? "close" : "not met") : "pending" },
    { target: "H1 (radar): paddy-flooding index from Sentinel-1 at pixel level", result: "pixel check F1 0.19 vs 0.70 target: used only as a district seasonal signal, reported as a negative result", v: "not met" },
  ];
  return (
    <section className="card p-5">
      <div className="kicker mb-2">What the proposal promised, and what the backtest shows</div>
      <table className="w-full text-[12.5px]">
        <tbody>
          {rows.map((r) => (
            <tr key={r.target} className="border-t align-top first:border-t-0">
              <td className="py-1.5 pr-3">{r.target}</td>
              <td className="py-1.5 pr-3 muted">{r.result}</td>
              <td className="py-1.5 text-right"><span className="chip" style={{ background: VCOL[r.v].bg, color: VCOL[r.v].fg }}>{r.v}</span></td>
            </tr>
          ))}
        </tbody>
      </table>
      <div className="mt-2 text-[11.5px] faint">Out-of-fold, 2012–2024 issue weeks; 2025 onwards stays locked. Error is MAE of the 3-week total per district.</div>
    </section>
  );
}

function Drivers() {
  const [d, setD] = useState<DriversResponse | null>(null);
  const [head, setHead] = useState<"count" | "surgeE">("count");
  useEffect(() => {
    v2.drivers().then(setD).catch(() => setD(null));
  }, []);
  const rows = d?.heads[head]?.groups.filter((g) => g.share > 0.001) ?? [];
  return (
    <section className="card p-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="kicker">What the model leans on</div>
        <div className="seg">
          <button aria-pressed={head === "count"} onClick={() => setHead("count")}>How many cases</button>
          <button aria-pressed={head === "surgeE"} onClick={() => setHead("surgeE")}>Surge or not</button>
        </div>
      </div>
      {!d ? <p className="mt-2 text-[13px] muted">Loading…</p> : (
        <>
          <ul className="mt-3 space-y-1.5 text-[12.5px]">
            {rows.map((g) => (
              <li key={g.group} className="grid grid-cols-[150px_1fr_44px] items-center gap-2">
                <span>{g.group}</span>
                <span className="h-2.5 rounded-full" style={{ background: "#ece6d9" }}>
                  <span className="block h-full rounded-full" style={{ width: `${Math.max(2, g.share * 100)}%`, background: g.group === "Rainfall" ? "#2f5d3a" : "#a99f8b" }} />
                </span>
                <span className="tnum text-right">{pct(g.share)}</span>
              </li>
            ))}
          </ul>
          <p className="mt-2 text-[11.5px] faint">{d.detector}: share of split gain. Soil moisture and radar flooding score zero because they were not in the training data; they are shown, not used.</p>
        </>
      )}
    </section>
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
