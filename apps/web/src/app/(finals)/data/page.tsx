"use client";

import { useCallback, useEffect, useState } from "react";
import { ErrorBox, Loading } from "@/components/finals/states";
import { fmtDate, pct, v2, type AutoStatus, type QualityResponse, type SourcesResponse } from "@/lib/v2";

const STATUS: Record<string, { label: string; color: string }> = {
  fresh: { label: "Fresh", color: "var(--accent)" },
  stale: { label: "Stale", color: "var(--t-advisory)" },
  missing: { label: "Not downloaded", color: "var(--t-warning)" },
  static: { label: "Static", color: "var(--ink-3)" },
};

const STEPS = [
  { t: "Collect", d: "Weekly report PDFs, satellite rainfall, soil moisture, radar, forecasts" },
  { t: "Check", d: "District rows must add up to the national row; age and range checks on every input" },
  { t: "Align", d: "Everything joined by reporting week, only using what was public on each date" },
  { t: "Forecast", d: "Two models (count + trees), calibrated blend, honest 80% ranges" },
  { t: "Decide", d: "One ordered rule set: Watch, Advisory, Warning, or Unverified" },
];

export default function DataPage() {
  const [d, setD] = useState<SourcesResponse | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [q, setQ] = useState<QualityResponse | null>(null);
  const [auto, setAuto] = useState<AutoStatus | null>(null);
  const load = useCallback(() => {
    v2.sources().then(setD).catch((e) => setErr(String(e.message ?? e)));
    v2.quality().then(setQ).catch(() => setQ(null));
    v2.auto().then(setAuto).catch(() => setAuto(null));
  }, []);
  useEffect(load, [load]);

  const refresh = async () => {
    setBusy(true);
    setMsg(null);
    try {
      const r = await v2.refreshEnv();
      setMsg(r.ok ? `Done: rainfall now runs to ${fmtDate(r.rain_mm_last_day)}.` : `Source unreachable, kept the saved copy. ${r.errors.join("; ")}`);
      load();
    } catch (e) {
      setMsg(String((e as Error).message));
    } finally {
      setBusy(false);
    }
  };

  if (err) return <ErrorBox msg={err} />;
  if (!d) return <Loading />;
  const xc = d.diseases.leptospirosis_cross_check_vs_DISC;
  const cases = d.items.find((i) => i.key === "cases");

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <div className="kicker">Every input, where it comes from, and how old it is right now</div>
          <h1 className="serif mt-1 text-[28px] font-semibold tracking-tight">The data, live</h1>
        </div>
        <button className="btn btn-primary" onClick={refresh} disabled={busy}>{busy ? <span className="pulse">Fetching from Open-Meteo…</span> : "Fetch latest rainfall now"}</button>
      </div>
      {msg && <div className="card px-4 py-2.5 text-[13px]">{msg}</div>}

      <div className="grid grid-cols-1 gap-3 md:grid-cols-5">
        {STEPS.map((s, i) => (
          <div key={s.t} className="card relative px-4 py-3">
            <div className="kicker">Step {i + 1}</div>
            <div className="serif text-[18px] font-semibold">{s.t}</div>
            <div className="mt-0.5 text-[12.5px] muted leading-snug">{s.d}</div>
          </div>
        ))}
      </div>

      <section className="card overflow-hidden">
        <table className="w-full text-[13px]">
          <thead>
            <tr className="border-b text-left">
              {["Input", "Status", "Newest data", "How it is gathered", "Source and licence"].map((h) => (
                <th key={h} className="kicker px-4 py-2.5 font-semibold">{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {d.items.map((it) => {
              const st = STATUS[it.status];
              return (
                <tr key={it.key} className="border-b align-top last:border-0">
                  <td className="px-4 py-3">
                    <div className="font-medium">{it.name}</div>
                    <div className="text-[11.5px] faint">{it.used_by_model ? "used by the model" : "context only"}</div>
                  </td>
                  <td className="px-4 py-3 whitespace-nowrap">
                    <span className="flex items-center gap-1.5"><span className="inline-block h-2 w-2 rounded-full" style={{ background: st.color }} />{st.label}</span>
                  </td>
                  <td className="px-4 py-3 whitespace-nowrap tnum">
                    <div>{it.last_observation ? fmtDate(it.last_observation) : "–"}</div>
                    <div className="text-[11.5px] faint">{it.age_days !== null && it.age_days !== undefined ? `${it.age_days} days ago` : it.coverage}</div>
                    {it.typical_delay && <div className="text-[11.5px] faint">usual delay {it.typical_delay.replace(/^~/, "")}</div>}
                  </td>
                  <td className="max-w-[420px] px-4 py-3 muted leading-snug">{it.how}</td>
                  <td className="max-w-[320px] px-4 py-3 leading-snug">
                    <a href={it.url} target="_blank" rel="noreferrer" className="underline decoration-[#d4ccbb] underline-offset-2 hover:decoration-[var(--ink)]">{it.source}</a>
                    <div className="text-[11.5px] faint">{it.licence}</div>
                    {it.fetched_at && <div className="text-[11.5px] faint">fetched {it.fetched_at.replace("T", " ")}</div>}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </section>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <section className="card p-5">
          <div className="kicker mb-1">Why forecast at all?</div>
          <div className="serif text-[34px] font-semibold leading-none" style={{ color: "var(--t-advisory)" }}>{q?.median_upload_lag_weeks ? `${q.median_upload_lag_weeks.toFixed(1)} weeks` : "~8 weeks"}</div>
          <p className="mt-2 text-[13px]">is the {q?.median_upload_lag_weeks ? "measured median" : "usual"} gap between a week ending and its case counts appearing in the public report{q?.median_upload_lag_weeks ? " (last two years of uploads)" : ""}. Newest accepted report right now: <b>{fmtDate(cases?.last_observation)}</b>. Rainfall is available within days. LeptoWatch uses the fast signals to see what the slow one will show.</p>
        </section>
        <section className="card p-5">
          <div className="kicker mb-1">Is our case data right?</div>
          {xc ? (
            <>
              <div className="serif text-[34px] font-semibold leading-none" style={{ color: "var(--accent)" }}>{(xc.exact_agreement * 100).toFixed(1)}%</div>
              <p className="mt-2 text-[13px]">of {xc.rows_compared.toLocaleString()} district-weeks match an independent extraction (DISC dataset, {xc.period[0].slice(0, 4)}–{xc.period[1].slice(0, 4)}) exactly; {(xc.within_1_case * 100).toFixed(1)}% within one case. Each report is also accepted only if its 26 rows add up to the national total.</p>
            </>
          ) : <p className="muted text-[13px]">Run scripts/build_disease_panel.py to compute the cross-check.</p>}
        </section>
        <section className="card p-5">
          <div className="kicker mb-1">Refresh log</div>
          {Object.keys(d.refresh_log).length === 0 && !d.last_refresh_attempt ? (
            <p className="text-[13px] muted">No refresh run on this machine yet. Run <code className="rounded bg-[#efe9dc] px-1">python -m app.live.refresh all</code> in apps/api.</p>
          ) : (
            <ul className="space-y-1.5 text-[12.5px]">
              {Object.entries(d.refresh_log).map(([k, v]) => (
                <li key={k} className="flex justify-between gap-3"><span>{k}</span><span className="faint">{v.ok ? "ok" : "failed"} · {v.at.replace("T", " ")}</span></li>
              ))}
              {d.last_refresh_attempt && (
                <li className="flex justify-between gap-3"><span>last live fetch</span><span className="faint">{d.last_refresh_attempt.errors.length ? "failed (kept cache)" : "ok"} · {d.last_refresh_attempt.attempted_at.replace("T", " ")}</span></li>
              )}
            </ul>
          )}
        </section>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-[1.4fr_1fr]">
        <QualityPanel q={q} />
        <AutoPanel a={auto} />
      </div>
    </div>
  );
}

function Big({ v, l, c }: { v: string; l: string; c?: string }) {
  return (
    <div className="rounded-xl px-3 py-2.5" style={{ background: "#f4efe4" }}>
      <div className="serif tnum text-[24px] font-semibold leading-none" style={{ color: c }}>{v}</div>
      <div className="mt-1 text-[11.5px] muted leading-snug">{l}</div>
    </div>
  );
}

function QualityPanel({ q }: { q: QualityResponse | null }) {
  return (
    <section className="card p-5">
      <div className="kicker mb-2">Report quality: every PDF is checked before it is used</div>
      {!q ? <p className="text-[13px] muted">Loading…</p> : !q.available ? (
        <p className="text-[13px] muted">{q.note}</p>
      ) : (
        <>
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
            <Big v={(q.pdfs ?? 0).toLocaleString()} l="weekly report PDFs read" />
            <Big v={(q.accepted ?? 0).toLocaleString()} l="accepted: 26 districts add up to the national row" c="var(--accent)" />
            <Big v={(q.held_for_review ?? 0).toLocaleString()} l="held for review, never used silently" c="var(--t-advisory)" />
            <Big v={pct(q.ytd_exact_share, 1)} l="weeks where year-to-date totals agree exactly" />
          </div>
          <p className="mt-3 text-[12.5px] muted">
            Newest report: week of <b>{fmtDate(q.latest_week_start)}</b>. In the last 52 accepted weeks, {q.weeks_last_year_with_all_26} of {q.weeks_last_year} have all 26 districts.
            {q.week_anomalies ? ` ${q.week_anomalies} reports had a week-number anomaly and ${q.duplicates ?? 0} were duplicates; both are flagged.` : ""}
          </p>
          {q.review_queue_tail && q.review_queue_tail.length > 0 && (
            <details className="mt-2 text-[12px]">
              <summary className="cursor-pointer muted">Review queue ({q.review_queue_rows} reports): newest entries</summary>
              <table className="mt-1.5 w-full text-left">
                <thead><tr className="faint"><th className="py-1 pr-2 font-medium">Report</th><th className="pr-2 font-medium">Year / week</th><th className="font-medium">Why held</th></tr></thead>
                <tbody>
                  {q.review_queue_tail.map((r, i) => (
                    <tr key={i} className="border-t"><td className="py-1 pr-2 truncate max-w-[220px]">{r.pdf}</td><td className="pr-2 tnum">{r.year} / {r.epi_week}</td><td>{r.why}</td></tr>
                  ))}
                </tbody>
              </table>
            </details>
          )}
        </>
      )}
    </section>
  );
}

function when(iso?: string) {
  return iso ? iso.replace("T", " ").slice(0, 16) : "–";
}

function AutoPanel({ a }: { a: AutoStatus | null }) {
  return (
    <section className="card p-5">
      <div className="kicker mb-2">Automatic updates</div>
      {!a ? <p className="text-[13px] muted">Loading…</p> : !a.enabled ? (
        <p className="text-[13px] muted">Switched off on this server ({a.how_to_disable.replace("set ", "")}). Updates run from the refresh commands instead.</p>
      ) : (
        <ul className="space-y-2.5 text-[13px]">
          <li>
            <div className="flex justify-between gap-2"><b>Rainfall, soil, 7-day forecast</b><span className="faint text-[12px]">every {a.env_every_hours} h</span></div>
            <div className="text-[12px] muted">
              Last: {when(a.env.last_run)} {a.env.ok === false ? "· failed, kept the saved copy" : a.env.ok ? `· rain to ${fmtDate(a.env.rain_last_day)}` : ""} · next {when(a.env.next_run)}
            </div>
          </li>
          <li>
            <div className="flex justify-between gap-2"><b>New Weekly Epidemiological Report</b><span className="faint text-[12px]">every {a.wer_every_hours} h</span></div>
            <div className="text-[12px] muted">
              {a.wer.skipped ? a.wer.note : <>Last check: {when(a.wer.last_run)} {a.wer.ok === false ? `· failed (${a.wer.errors?.[0] ?? ""})` : a.wer.ok ? (a.wer.rebuilt ? `· ${a.wer.new_pdfs} new report(s) added` : "· no new report") : ""} · next {when(a.wer.next_run)}</>}
            </div>
          </li>
          <li className="text-[12px] faint">Each update rebuilds the forecast table; a failed fetch keeps the last good copy and is logged here.</li>
        </ul>
      )}
    </section>
  );
}
