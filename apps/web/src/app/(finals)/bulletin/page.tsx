"use client";

import { useEffect, useState } from "react";
import { LogoMark } from "@/components/brand/logo";
import { ErrorBox, Loading } from "@/components/finals/states";
import { TierChip } from "@/components/finals/tier-chip";
import { TIER_MEANING } from "@/components/finals/tiers";
import { fmtDate, fmtRange, num, pct, v2, type MatrixResponse, type NowResponse } from "@/lib/v2";

// Escalation prompts only: the prototype never directs treatment or prophylaxis. Clinical and
// public-health decisions rest with the RE, MOH and national guidelines.
const LEPTO_ACTIONS: Record<string, string> = {
  Warning: "Escalate to the Regional Epidemiologist and MOH today for review; check readiness (diagnostics, supplies, prevention messaging) under national guidelines.",
  Advisory: "Flag to the RE and MOH for review this week; check readiness and plan prevention messaging with farmer organisations.",
  Watch: "Watch the next reports closely; confirm counts with the RE; keep readiness under review.",
  Unverified: "Treat as Elevated until fresh reports arrive; confirm counts with the RE.",
};

export default function BulletinPage() {
  const [now, setNow] = useState<NowResponse | null>(null);
  const [m, setM] = useState<MatrixResponse | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    v2.now().then(setNow).catch((e) => setErr(String(e.message ?? e)));
    v2.matrix().then(setM).catch(() => setM(null));
  }, []);

  if (err) return <ErrorBox msg={err} />;
  if (!now) return <Loading />;

  const alerted = now.areas.filter((a) => a.model_tier !== "None");
  const multi = (m?.areas ?? []).filter((a) => a.n_flagged >= 2).slice(0, 8);
  const label = (k: string) => m?.diseases.find((d) => d.key === k)?.label ?? k;
  const win = fmtRange(now.target_window.start, now.target_window.end);

  const text = [
    `LeptoWatch weekly bulletin, issued ${fmtDate(now.issue_week)}`,
    `Leptospirosis outlook for ${win}:`,
    ...(alerted.length
      ? alerted.map((a) => `- ${a.rdhs}: ${a.model_tier} (${pct(a.pE)} chance of a surge; expected ${num(a.lo)}-${num(a.hi)} cases)`)
      : ["- No district above its usual level."]),
    ...(now.data_ok ? [] : [`Inputs too old to verify (${now.problems.join("; ")}): treat flagged districts as Elevated.`]),
    ...(multi.length ? ["Districts with two or more diseases above usual:", ...multi.map((a) => `- ${a.rdhs}: ${a.flagged.map(label).join(", ")}`)] : []),
    "Research prototype, not approved for operational use; population-level outlook only, not treatment advice. Decisions rest with the RE/MOH.",
  ].join("\n");

  const copy = async () => {
    await navigator.clipboard.writeText(text);
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  };

  return (
    <div className="mx-auto max-w-[900px] space-y-4">
      <div className="no-print flex flex-wrap items-center justify-between gap-2">
        <span className="kicker">The page a Regional Epidemiologist receives every Monday</span>
        <div className="flex gap-2">
          <button className="btn" onClick={copy}>{copied ? "Copied" : "Copy as message"}</button>
          <button className="btn btn-primary" onClick={() => window.print()}>Print or save as PDF</button>
        </div>
      </div>

      <article className="card print-card space-y-5 p-8">
        <header className="flex items-start justify-between gap-4 border-b pb-4">
          <div className="flex items-center gap-3">
            <LogoMark size={44} />
            <div>
              <div className="serif text-[24px] font-semibold leading-tight">LeptoWatch weekly bulletin</div>
              <div className="text-[13px] muted">Leptospirosis outlook for {win} · 26 RDHS areas</div>
            </div>
          </div>
          <div className="text-right text-[12.5px]">
            <div>Issued <b>Monday {fmtDate(now.issue_week)}</b></div>
            <div className="muted">Cases to {fmtDate(now.inputs.cases?.last)} · rain to {fmtDate(now.inputs.rain?.last)}</div>
          </div>
        </header>

        {!now.data_ok && (
          <div className="rounded-lg px-4 py-2.5 text-[13px]" style={{ background: "#fbf3df" }}>
            <b>Inputs too old to verify</b> ({now.problems.join("; ")}). Districts below are the model&apos;s view; treat them as Elevated until fresh reports arrive.
          </div>
        )}

        <section>
          <div className="mb-2 flex gap-4 text-[13px]">
            {(["Warning", "Advisory", "Watch"] as const).map((t) => (
              <span key={t} className="flex items-center gap-1.5"><TierChip tier={t} size="sm" /><b className="tnum">{now.tier_counts[t] ?? 0}</b></span>
            ))}
            <span className="muted">· {now.tier_counts.None ?? 0} districts with no alert</span>
          </div>
          {alerted.length === 0 ? (
            <p className="text-[13.5px]">No district is expected to exceed its usual level for this time of year.</p>
          ) : (
            <table className="w-full text-[12.5px]">
              <thead>
                <tr className="text-left faint">
                  <th className="py-1 font-medium">District</th>
                  <th className="font-medium">Tier</th>
                  <th className="text-right font-medium">Chance</th>
                  <th className="px-2 text-right font-medium">Expected (80%)</th>
                  <th className="font-medium">Why · what to do</th>
                </tr>
              </thead>
              <tbody>
                {alerted.map((a) => (
                  <tr key={a.rdhs} className="border-t align-top">
                    <td className="py-1.5 pr-2 font-medium">{a.rdhs}</td>
                    <td className="py-1.5 pr-2"><TierChip tier={a.model_tier} size="sm" /></td>
                    <td className="py-1.5 text-right tnum">{pct(a.pE)}</td>
                    <td className="px-2 py-1.5 text-right tnum">{num(a.lo)}–{num(a.hi)}</td>
                    <td className="py-1.5">
                      <div className="muted">{(a.reasons.slice(0, 2).join("; ") || TIER_MEANING[a.model_tier]).replace(/^./, (c) => c.toUpperCase())}</div>
                      <div>{LEPTO_ACTIONS[a.model_tier]}</div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>

        {multi.length > 0 && (
          <section>
            <div className="kicker mb-1.5">Same reports, other diseases: districts with two or more above usual</div>
            <ul className="grid grid-cols-1 gap-x-6 gap-y-1 text-[12.5px] sm:grid-cols-2">
              {multi.map((a) => (
                <li key={a.rdhs}><b>{a.rdhs}</b>: {a.flagged.map(label).join(", ")}</li>
              ))}
            </ul>
          </section>
        )}

        <footer className="border-t pt-3 text-[11px] faint">
          Probability that reported cases over the window exceed the district&apos;s usual (75th percentile) level for this time of year; ranges cover 80% of outcomes in the 2012–2024 backtest.
          Sources: Weekly Epidemiological Report (Epidemiology Unit), Open-Meteo ERA5 rainfall. Research and demonstration prototype by RootBotZ, not validated or approved for operational use: a population-level outlook, not clinical or treatment advice. Any action is decided by the RE, MOH and national guidelines.
        </footer>
      </article>
    </div>
  );
}
