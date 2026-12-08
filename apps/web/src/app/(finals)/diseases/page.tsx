"use client";

import { useEffect, useMemo, useState } from "react";
import { Bar, BarChart, CartesianGrid, Cell, ComposedChart, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { SriLankaMap, type MapCell } from "@/components/finals/sri-lanka-map";
import { ErrorBox, Loading } from "@/components/finals/states";
import { TierChip } from "@/components/finals/tier-chip";
import { TIER_COLOR } from "@/components/finals/tiers";
import { fmtDate, fmtRange, num, pct, v2, type DiseaseInfo, type DiseaseLatest, type DiseaseSeries, type MatrixResponse } from "@/lib/v2";

const tooltipStyle = { background: "#fffdf8", border: "1px solid #e4ded1", borderRadius: 10, fontSize: 12 };

export default function DiseasesPage() {
  const [list, setList] = useState<DiseaseInfo[] | null>(null);
  const [key, setKey] = useState("dengue");
  const [d, setD] = useState<DiseaseLatest | null>(null);
  const [sel, setSel] = useState<string | null>(null);
  const [series, setSeries] = useState<DiseaseSeries | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [view, setView] = useState<"all" | "one">("all");
  const [matrix, setMatrix] = useState<MatrixResponse | null>(null);
  const [wantArea, setWantArea] = useState<string | null>(() =>
    typeof window === "undefined" ? null : new URLSearchParams(window.location.search).get("area"),
  );

  useEffect(() => {
    v2.matrix().then(setMatrix).catch(() => setMatrix(null));
  }, []);
  useEffect(() => { v2.diseases().then((r) => setList(r.diseases)).catch((e) => setErr(String(e.message ?? e))); }, []);
  useEffect(() => {
    v2.disease(key).then((r) => { setD(r); setSel((cur) => cur ?? wantArea ?? r.areas[0]?.rdhs ?? null); }).catch((e) => setErr(String(e.message ?? e)));
  }, [key, wantArea]);
  useEffect(() => { if (sel) v2.diseaseSeries(key, sel).then(setSeries).catch(() => setSeries(null)); }, [key, sel]);

  const cells = useMemo(() => {
    const out: Record<string, MapCell> = {};
    d?.areas.forEach((a) => { out[a.rdhs] = { fill: TIER_COLOR[a.tier], title: `${a.rdhs}: ${a.tier} · P(surge) ${pct(a.pE)}` }; });
    return out;
  }, [d]);

  if (err) return <ErrorBox msg={err} />;
  if (!list) return <Loading />;
  const area = d?.areas.find((a) => a.rdhs === sel) ?? d?.areas[0];
  const info = list.find((x) => x.key === key);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <div className="kicker">Same engine, same map, same rainfall · only the disease configuration changes</div>
          <h1 className="serif mt-1 text-[28px] font-semibold tracking-tight">One platform for any notifiable disease</h1>
        </div>
        <div className="seg">
          <button aria-pressed={view === "all"} onClick={() => setView("all")}>Every disease, every district</button>
          <button aria-pressed={view === "one"} onClick={() => setView("one")}>One disease in depth</button>
        </div>
      </div>

      {view === "all" && (
        matrix ? (
          <AllDiseases
            m={matrix}
            focus={wantArea ?? sel}
            onPick={(disease, rdhs) => { setKey(disease); setSel(rdhs); setWantArea(rdhs); setView("one"); }}
          />
        ) : <Loading />
      )}
      {view === "one" && (<>

      <div className="flex flex-wrap gap-2">
        {list.map((x) => (
          <button key={x.key} onClick={() => setKey(x.key)} className="btn" style={x.key === key ? { background: "var(--ink)", color: "#fffdf8", borderColor: "var(--ink)" } : undefined}>
            {x.label}
            <span className="faint text-[11px]" style={x.key === key ? { color: "#cfc6b3" } : undefined}>to {x.last_week.slice(0, 4)}</span>
          </button>
        ))}
      </div>

      {!d || d.disease !== key ? <Loading /> : (
        <div className="grid grid-cols-1 gap-4 xl:grid-cols-[minmax(320px,400px)_1fr]">
          <section className="card flex flex-col items-center p-4">
            <div className="mb-2 w-full">
              <div className="serif text-[22px] font-semibold">{d.label}</div>
              <div className="text-[12.5px] muted">Data to week of {fmtDate(d.latest_data_week)} · forecasting {fmtRange(d.forecast_window.start, d.forecast_window.end)}</div>
              {d.data_age_days > 120 && (
                <div className="mt-2 rounded-lg px-3 py-2 text-[12px]" style={{ background: "#fbf3df" }}>
                  This disease&apos;s public series ends in {d.latest_data_week.slice(0, 4)}. Run <code>python -m app.live.refresh wer</code> to extend it to this week with our all-disease parser.
                </div>
              )}
            </div>
            <SriLankaMap cells={cells} selected={sel} onSelect={setSel} height={470} />
            <div className="mt-2 flex flex-wrap justify-center gap-x-4 text-[12px] muted">
              {["Warning", "Advisory", "Watch", "None"].map((t) => (
                <span key={t} className="flex items-center gap-1.5"><span className="inline-block h-3 w-3 rounded-sm" style={{ background: TIER_COLOR[t] }} />{t === "None" ? "No alert" : t} <span className="faint tnum">{d.tier_counts[t] ?? 0}</span></span>
              ))}
            </div>
          </section>

          <div className="flex min-w-0 flex-col gap-4">
            <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
              <section className="card p-5">
                {area && (
                  <>
                    <div className="flex items-start justify-between">
                      <div>
                        <div className="kicker">District</div>
                        <div className="serif text-[24px] font-semibold">{area.rdhs}</div>
                      </div>
                      <TierChip tier={area.tier} />
                    </div>
                    <div className="mt-3 grid grid-cols-3 gap-2 text-[12px]">
                      <MiniStat label="Chance of surge" value={pct(area.pE)} />
                      <MiniStat label="Next 3 weeks" value={`${num(area.lo)}–${num(area.hi)}`} />
                      <MiniStat label="Usual level" value={num(area.thrE)} />
                    </div>
                    <div className="mt-2 text-[12px] muted">Last week {num(area.last_week_cases)} cases · last 4 weeks {num(area.last_4w)}{area.aberration ? " · unusual jump this week (EARS-C2)" : ""}</div>
                    {area.provisional_spike && (
                      <div className="mt-1.5 rounded-lg px-2.5 py-1.5 text-[12px]" style={{ background: "#fbf3df" }}>
                        <b>Check this number.</b> The newest week jumps over 8 times above the previous two months, the same pattern as earlier misprints the watchdog removed. It stays visible but should be confirmed before acting.
                      </div>
                    )}
                    {matrix && (() => {
                      const acts = matrix.diseases.find((x) => x.key === key)?.actions ?? [];
                      return area.tier !== "None" && acts.length > 0 ? (
                        <div className="mt-2 rounded-lg border px-3 py-2 text-[12.5px]" style={{ borderColor: "#d9e3d3", background: "#f1f5ee" }}>
                          <div className="kicker mb-1" style={{ color: "var(--accent)" }}>Typical responses to review with the RE/MOH</div>
                          <ul className="list-disc space-y-0.5 pl-4">{acts.map((t) => <li key={t}>{t}</li>)}</ul>
                        </div>
                      ) : null;
                    })()}
                  </>
                )}
                <div className="mt-3 h-[150px]">
                  {series && (
                    <ResponsiveContainer>
                      <ComposedChart data={series.points} margin={{ top: 6, right: 4, left: -20, bottom: 0 }}>
                        <CartesianGrid vertical={false} stroke="#ece6d9" />
                        <XAxis dataKey="week" tickFormatter={(w: string) => fmtDate(w, false)} tick={{ fontSize: 10, fill: "#8b867b" }} interval={12} tickLine={false} />
                        <YAxis tick={{ fontSize: 10, fill: "#8b867b" }} tickLine={false} axisLine={false} />
                        <Bar dataKey="cases" fill="#6b6559" maxBarSize={5} isAnimationActive={false} name="Reported" />
                        <Line dataKey="elevated_per_week" stroke="#dd7a2c" strokeDasharray="4 3" dot={false} isAnimationActive={false} name="Usual level (per week)" />
                        <Tooltip contentStyle={tooltipStyle} labelFormatter={(w) => `Week of ${fmtDate(String(w))}`} />
                      </ComposedChart>
                    </ResponsiveContainer>
                  )}
                </div>
              </section>

              <section className="card p-5">
                <div className="kicker mb-2">Does the engine earn its place for {d.label.toLowerCase()}?</div>
                {d.skill.available ? (
                  <>
                    <div className="serif text-[32px] font-semibold leading-none" style={{ color: (d.skill.skill_vs_seasonal ?? 0) > 0 ? "var(--accent)" : "var(--t-warning)" }}>
                      {Math.round((d.skill.skill_vs_seasonal ?? 0) * 100)}% lower error
                    </div>
                    <p className="mt-2 text-[13px]">than the seasonal average, over {d.skill.n?.toLocaleString()} district-weeks in {d.skill.years?.[0]}–{d.skill.years?.[1]} (MAE {d.skill.mae_engine} vs {d.skill.mae_seasonal_average}).</p>
                    <p className="mt-1 text-[12.5px] muted">Watch flags {pct(d.skill.watch_recall)} of surge windows; {pct(d.skill.watch_precision)} of its alerts are followed by one.</p>
                  </>
                ) : <p className="muted text-[13px]">Not enough history to score.</p>}
                <div className="mt-3 border-t pt-3 text-[12.5px]">
                  <div><span className="faint">Spread by</span> {d.route}</div>
                  <div><span className="faint">Environmental link</span> {d.env_link}</div>
                  <div className="faint mt-1 text-[11.5px]">Sources: {info?.sources.join(", ")}</div>
                  {d.quality_flags && (d.quality_flags.repeated_weeks + d.quality_flags.isolated_spikes > 0) && (
                    <div className="mt-1 text-[11.5px]">
                      <span className="faint">Watchdog</span> set {d.quality_flags.repeated_weeks} copied weeks and {d.quality_flags.isolated_spikes} implausible spikes to missing (never guessed)
                    </div>
                  )}
                </div>
              </section>
            </div>

            <section className="card p-5">
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <div className="kicker">Rainfall now, cases later: correlation by lag</div>
                <div className="text-[11.5px] faint">weekly rainfall anomaly vs case anomaly k weeks later, all districts</div>
              </div>
              {d.rain_link.available && d.rain_link.by_lag ? (
                <div className="mt-2 h-[160px]">
                  <ResponsiveContainer>
                    <BarChart data={d.rain_link.by_lag} margin={{ top: 6, right: 4, left: -20, bottom: 0 }}>
                      <CartesianGrid vertical={false} stroke="#ece6d9" />
                      <XAxis dataKey="lag_weeks" tick={{ fontSize: 10.5, fill: "#8b867b" }} tickLine={false} label={{ value: "weeks after rain", fontSize: 10.5, fill: "#8b867b", position: "insideBottomRight", offset: -2 }} />
                      <YAxis tick={{ fontSize: 10.5, fill: "#8b867b" }} tickLine={false} axisLine={false} tickFormatter={(v: number) => v.toFixed(2)} />
                      <Tooltip contentStyle={tooltipStyle} formatter={(v) => [Number(v).toFixed(3), "correlation"]} labelFormatter={(l) => `${l} weeks after rain`} />
                      <Bar dataKey="r" isAnimationActive={false}>
                        {d.rain_link.by_lag.map((b) => <Cell key={b.lag_weeks} fill={b.lag_weeks === d.rain_link.strongest_lag_weeks ? "#2f5d3a" : "#b7c4ad"} />)}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <p className="mt-2 text-[13px] muted">{d.rain_link.note}</p>
              )}
              <div className="mt-3 rounded-lg px-3 py-2 font-mono text-[11.5px]" style={{ background: "#f4efe4" }}>
                {`diseases.${d.disease} = { counts: WER Table 1 column, endemic channel: P75/P90 of 3-week totals, horizon: 3 weeks, env lag: ${d.env_link.match(/\d+ to \d+/)?.[0] ?? "auto"} weeks }`}
              </div>
            </section>
          </div>
        </div>
      )}
      </>)}
    </div>
  );
}

function MiniStat({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg px-2.5 py-2" style={{ background: "#f4efe4" }}>
      <div className="muted text-[11px]">{label}</div>
      <div className="serif tnum text-[20px] font-semibold leading-tight">{value}</div>
    </div>
  );
}

const TIER_RANK: Record<string, number> = { None: 0, Watch: 1, Advisory: 2, Warning: 3, Unverified: 1 };

function AllDiseases({ m, focus, onPick }: { m: MatrixResponse; focus: string | null; onPick: (disease: string, rdhs: string) => void }) {
  const [area, setArea] = useState<string | null>(focus);
  const cur = m.areas.find((a) => a.rdhs === area) ?? m.areas[0];
  const busiest = m.areas.filter((a) => a.n_flagged >= 2).length;
  return (
    <div className="grid grid-cols-1 gap-4 xl:grid-cols-[1fr_360px]">
      <section className="card overflow-hidden">
        <div className="flex flex-wrap items-baseline justify-between gap-2 border-b px-4 py-2.5">
          <span className="kicker">All {m.diseases.length} diseases × 26 districts · one parser, one map, one rain table, one set of rules</span>
          <span className="text-[11.5px] faint">{busiest} districts have two or more diseases above their usual level</span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-[12.5px]">
            <thead>
              <tr className="text-left">
                <th className="sticky left-0 bg-[#fffdf8] px-3 py-1.5 font-medium faint">District</th>
                {m.diseases.map((d) => (
                  <th key={d.key} className="px-1 py-1.5 text-center font-medium faint" title={`${d.label}: data to ${fmtDate(d.as_of_week)} · ${d.engine}`}>
                    <div className="leading-tight">{d.label.replace("Viral h", "H").replace(" fever", "").replace(" poisoning", " pois.")}</div>
                    <div className="text-[10px] faint">{d.lag_weeks[0]}–{d.lag_weeks[1]} wk lag</div>
                  </th>
                ))}
                <th className="px-2 py-1.5 text-right font-medium faint">Flagged</th>
              </tr>
            </thead>
            <tbody>
              {m.areas.map((a) => (
                <tr key={a.rdhs} onClick={() => setArea(a.rdhs)} className="cursor-pointer hover:bg-[#f3eee3]" style={{ background: a.rdhs === cur.rdhs ? "#efe9dc" : undefined }}>
                  <td className="sticky left-0 whitespace-nowrap px-3 py-[3px]" style={{ background: "inherit" }}>{a.rdhs}</td>
                  {m.diseases.map((d) => {
                    const c = a.cells[d.key];
                    if (!c) return <td key={d.key} className="px-1 py-[3px] text-center faint">–</td>;
                    return (
                      <td key={d.key} className="px-1 py-[3px] text-center">
                        <button
                          onClick={(e) => { e.stopPropagation(); onPick(d.key, a.rdhs); }}
                          title={`${d.label} in ${a.rdhs}: ${c.tier}${c.unverified ? " (inputs too old to verify)" : ""} · P(surge) ${pct(c.pE)}${c.rain_pct != null ? ` · rain in lag window ${c.rain_pct}% of normal` : ""}`}
                          className="relative mx-auto block h-[18px] w-full max-w-[64px] rounded"
                          style={{ background: TIER_COLOR[c.tier] ?? "#eee", outline: c.unverified ? "1px dashed #8b7d55" : undefined, outlineOffset: -2 }}
                        >
                          {c.rain_primed && <span className="absolute right-1 top-1/2 h-1.5 w-1.5 -translate-y-1/2 rounded-full" style={{ background: "#1d3b25" }} />}
                        </button>
                      </td>
                    );
                  })}
                  <td className="px-2 py-[3px] text-right tnum">{a.n_flagged || ""}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="flex flex-wrap gap-x-4 gap-y-1 border-t px-4 py-2 text-[11.5px] muted">
          {["Warning", "Advisory", "Watch", "None"].map((t) => (
            <span key={t} className="flex items-center gap-1.5"><span className="inline-block h-3 w-3 rounded-sm" style={{ background: TIER_COLOR[t] }} />{t === "None" ? "No alert" : t}</span>
          ))}
          <span className="flex items-center gap-1.5"><span className="inline-block h-1.5 w-1.5 rounded-full" style={{ background: "#1d3b25" }} />Rain-primed{m.rain_as_of_week ? ` (rain to ${fmtDate(m.rain_as_of_week)})` : " (needs rainfall history)"}</span>
          <span>Click a cell to open that disease in that district.</span>
        </div>
      </section>

      <aside className="flex flex-col gap-4">
        <section className="card p-5">
          <div className="kicker">One district, every disease</div>
          <div className="serif text-[24px] font-semibold">{cur.rdhs}</div>
          <ul className="mt-2 space-y-1.5 text-[13px]">
            {m.diseases
              .filter((d) => cur.cells[d.key])
              .sort((x, y) => (TIER_RANK[cur.cells[y.key].tier] ?? 0) - (TIER_RANK[cur.cells[x.key].tier] ?? 0) || (cur.cells[y.key].pE ?? 0) - (cur.cells[x.key].pE ?? 0))
              .map((d) => {
                const c = cur.cells[d.key];
                return (
                  <li key={d.key} className="flex items-center justify-between gap-2">
                    <button className="truncate text-left hover:underline" onClick={() => onPick(d.key, cur.rdhs)}>{d.label}</button>
                    <span className="flex items-center gap-2">
                      {c.rain_pct != null && <span className="tnum text-[11.5px] faint" title="Rain in this disease's usual lag window, % of normal">{c.rain_pct}% rain</span>}
                      <span className="tnum text-[12px] muted">{pct(c.pE)}</span>
                      <TierChip tier={c.tier} size="sm" />
                    </span>
                  </li>
                );
              })}
          </ul>
          {cur.flagged.length > 0 && (
            <div className="mt-3 rounded-lg border px-3 py-2 text-[12.5px]" style={{ borderColor: "#d9e3d3", background: "#f1f5ee" }}>
              <div className="kicker mb-1" style={{ color: "var(--accent)" }}>For review with the RE/MOH: one visit, several jobs</div>
              <ul className="list-disc space-y-0.5 pl-4">
                {cur.flagged.slice(0, 3).map((k) => {
                  const d = m.diseases.find((x) => x.key === k);
                  return d?.actions[0] ? <li key={k}><b>{d.label}:</b> {d.actions[0]}</li> : null;
                })}
              </ul>
            </div>
          )}
        </section>
        <section className="card p-5 text-[12.5px]">
          <div className="kicker mb-1.5">Built once, reused for every disease</div>
          <ul className="space-y-1">
            {m.shared.map((x) => <li key={x} className="flex gap-2"><span style={{ color: "var(--accent)" }}>✓</span>{x}</li>)}
          </ul>
          <p className="mt-2 faint text-[11.5px]">{m.note}</p>
        </section>
      </aside>
    </div>
  );
}
