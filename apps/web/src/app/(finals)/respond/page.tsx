"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { ErrorBox, Loading } from "@/components/finals/states";
import { TierChip } from "@/components/finals/tier-chip";
import { fmtDate, fmtRange, num, pct, v2, type Contact, type DryRun, type MohRanking, type RespondDesk, type RespondRow } from "@/lib/v2";

const STATE: Record<string, { label: string; bg: string; fg: string }> = {
  new: { label: "New", bg: "#fbf3df", fg: "#8a5a12" },
  acknowledged: { label: "Acknowledged", bg: "var(--accent-soft)", fg: "var(--accent)" },
  escalated: { label: "Escalated", bg: "#f6e3dc", fg: "#9b3b1e" },
  closed: { label: "Closed", bg: "#efe9dc", fg: "var(--ink-2)" },
};
const ACTION_LABEL: Record<string, string> = {
  acknowledge: "Acknowledged", escalate: "Escalated to Epidemiology Unit", close: "Closed", message_drafted: "Message drafted",
  message_shared: "Message opened in", team_sent: "Sent to team group by", team_dry_run: "Dry run (nothing sent)", checklist: "Checklist", outcome: "Outcome recorded", note: "Note",
};

export default function RespondPage() {
  const [d, setD] = useState<RespondDesk | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [role, setRole] = useState<"re" | "eu">("re");
  const [sel, setSel] = useState<string | null>(null);
  const load = useCallback(() => {
    v2.respond()
      .then((r) => { setD(r); setErr(null); setSel((s) => s ?? r.rows[0]?.rdhs ?? null); })
      .catch((e) => setErr(String(e.message ?? e)));
  }, []);
  useEffect(load, [load]);

  const act = useCallback(async (action: string, rdhs: string | null, detail?: Record<string, string>) => {
    if (!d) return;
    await v2.act({ action, rdhs, issue_week: d.issue_week, detail });
    load();
  }, [d, load]);

  if (err) return <ErrorBox msg={err} />;
  if (!d) return <Loading />;
  const row = d.rows.find((r) => r.rdhs === sel) ?? d.rows[0];
  const counts = d.rows.reduce<Record<string, number>>((m, r) => ((m[r.state] = (m[r.state] ?? 0) + 1), m), {});

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <div className="kicker">Issued Monday {fmtDate(d.issue_week)} · for {fmtRange(d.target_window.start, d.target_window.end)}</div>
          <h1 className="serif mt-1 text-[28px] font-semibold tracking-tight">Response desk: from alert to action</h1>
          <p className="muted mt-1 text-[13.5px]">For the Regional Epidemiologist and the MOH offices in each district, with the Epidemiology Unit as the national escalation point.</p>
        </div>
        <div className="seg">
          <button aria-pressed={role === "re"} onClick={() => setRole("re")}>Regional Epidemiologist</button>
          <button aria-pressed={role === "eu"} onClick={() => setRole("eu")}>Epidemiology Unit (national)</button>
        </div>
      </div>

      <div className="card flex flex-wrap items-center gap-x-5 gap-y-1 px-4 py-2.5 text-[12.5px]" style={{ background: "#f1f5ee", borderColor: "#d9e3d3" }}>
        <b style={{ color: "var(--accent)" }}>Demo mode: nothing is ever sent to a health office.</b>
        <span>Messages to offices are drafts you send from your own phone or mail{d.sending?.enabled ? "; the rehearsal button sends only to our own team group" : ""}. Every step is recorded in the audit log below.</span>
        <span className="muted">Acknowledge within {d.ack_hours} h (by {d.ack_due.replace("T", " ")}) or the alert escalates to the Epidemiology Unit.</span>
      </div>

      {role === "eu" ? (
        <NationalView d={d} counts={counts} onOpen={(r) => { setSel(r); setRole("re"); }} act={act} />
      ) : (
        <div className="grid grid-cols-1 gap-4 xl:grid-cols-[300px_1fr]">
          <section className="card overflow-hidden">
            <div className="flex items-center justify-between border-b px-4 py-2.5">
              <span className="kicker">Needs attention ({d.rows.length})</span>
              <span className="text-[11px] faint">{counts.new ?? 0} new · {counts.acknowledged ?? 0} ack.</span>
            </div>
            <div className="border-b px-4 py-2 text-[11.5px] faint">Ranked by chance of a surge. In the 2019–24 backtest the top 5 each week were right 76% of the time (any district-week: 57%).</div>
            <ol className="max-h-[760px] overflow-y-auto">
              {d.rows.map((r, i) => (
                <li key={r.rdhs}>
                  <button onClick={() => setSel(r.rdhs)} className="grid w-full grid-cols-[18px_1fr_auto] items-center gap-2 px-4 py-2 text-left text-[13px] hover:bg-[#f3eee3]" style={{ background: r.rdhs === row?.rdhs ? "#efe9dc" : undefined }}>
                    <span className="faint tnum text-[11px]">{i + 1}</span>
                    <span className="min-w-0">
                      <span className="block truncate font-medium">{r.rdhs}</span>
                      <span className="text-[11px] muted">{pct(r.pE)} · {r.other_diseases.length ? `+${r.other_diseases.length} other disease${r.other_diseases.length > 1 ? "s" : ""}` : "leptospirosis"}</span>
                    </span>
                    <span className="flex flex-col items-end gap-1">
                      <TierChip tier={r.tier === "Unverified" ? "Unverified" : r.model_tier} size="sm" />
                      <StateChip s={r.state} overdue={d.overdue && r.state === "new"} />
                    </span>
                  </button>
                </li>
              ))}
              {d.rows.length === 0 && <li className="px-4 py-6 text-[13px] muted">No district needs attention this week.</li>}
            </ol>
          </section>
          {row && <District key={row.rdhs} d={d} r={row} act={act} reload={load} />}
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-[1.25fr_1fr]">
        <AuditLog d={d} />
        <Ledger d={d} reload={load} />
      </div>

      <UserPromise d={d} />
    </div>
  );
}

function StateChip({ s, overdue }: { s: string; overdue?: boolean }) {
  const st = overdue ? { label: "Overdue", bg: "#f6e3dc", fg: "#9b3b1e" } : STATE[s];
  return <span className="chip" style={{ background: st.bg, color: st.fg, fontSize: 10.5, height: 18 }}>{st.label}</span>;
}

// ------------------------------------------------------------------ one district
function District({ d, r, act, reload }: { d: RespondDesk; r: RespondRow; reload: () => void; act: (a: string, rdhs: string | null, detail?: Record<string, string>) => Promise<void> }) {
  const [channel, setChannel] = useState<"email" | "sms" | "whatsapp" | "telegram">("email");
  const [edits, setEdits] = useState<Record<string, string>>({});
  const text = edits[channel] ?? (channel === "email" ? r.message.body : r.message.sms);
  const setText = (t: string) => setEdits((m) => ({ ...m, [channel]: t }));
  const [copied, setCopied] = useState(false);
  const email = r.contact?.email ?? "";
  const links: Record<string, string> = {
    email: `mailto:${email}?subject=${encodeURIComponent(r.message.subject)}&body=${encodeURIComponent(text)}`,
    sms: `sms:?&body=${encodeURIComponent(text)}`,
    whatsapp: `https://wa.me/?text=${encodeURIComponent(text)}`,
    telegram: `https://t.me/share/url?url=${encodeURIComponent("https://leptowatch-self.vercel.app/bulletin")}&text=${encodeURIComponent(text)}`,
  };
  const copy = async () => {
    await navigator.clipboard.writeText(text);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
    act("message_drafted", r.rdhs, { channel });
  };
  return (
    <div className="flex min-w-0 flex-col gap-4">
      <section className="card p-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <div className="kicker">District</div>
            <h2 className="serif text-[26px] font-semibold leading-tight">{r.rdhs}</h2>
            <div className="mt-1 flex items-center gap-2 text-[12.5px]"><TierChip tier={r.tier} size="sm" />{r.tier === "Unverified" && <>model: <TierChip tier={r.model_tier} size="sm" /></>}<StateChip s={r.state} overdue={d.overdue && r.state === "new"} /></div>
          </div>
          <div className="flex flex-wrap gap-2">
            <button className="btn btn-primary" disabled={r.state !== "new"} onClick={() => act("acknowledge", r.rdhs)}>Acknowledge</button>
            <button className="btn" disabled={r.state === "escalated" || r.state === "closed"} onClick={() => act("escalate", r.rdhs, { to: "Epidemiology Unit" })}>Escalate to Epidemiology Unit</button>
            <button className="btn" disabled={r.state === "closed"} onClick={() => act("close", r.rdhs)}>Close</button>
          </div>
        </div>
        <div className="mt-3 grid grid-cols-2 gap-3 md:grid-cols-6">
          <Mini l="Chance of a surge" v={pct(r.pE)} />
          <Mini l="Expected cases (80%)" v={`${num(r.lo)}–${num(r.hi)}`} />
          <Mini l="Plan for up to" v={num(r.plan_hi ?? r.hi)} />
          <Mini l="Next 2 weeks above usual" v={r.next2 ? pct(r.next2.pE) : "–"} />
          <Mini l="Usual level" v={num(r.thrE35)} />
          <Mini l="Other diseases above usual" v={String(r.other_diseases.length)} />
        </div>
        <ul className="mt-3 space-y-1 text-[13px]">
          {r.reasons.slice(0, 3).map((x) => <li key={x} className="flex gap-2"><span style={{ color: "var(--accent)" }}>●</span>{x.charAt(0).toUpperCase() + x.slice(1)}</li>)}
          {r.field && (r.field.state === "saturated" || r.field.state === "wetter than usual") && <li className="flex gap-2"><span style={{ color: "#a0673a" }}>●</span>Field conditions: soil {r.field.state === "saturated" ? "saturated" : "wetter than usual"}{r.field.cultivation_window ? " in the cultivation season: worth discussing farmer awareness with the MOH" : ""} (context, not a trigger)</li>}
          {r.other_diseases.length > 0 && <li className="flex gap-2"><span style={{ color: "var(--t-advisory)" }}>●</span>Same reports also flag: {r.other_diseases.map((k) => k.replace("_", " ")).join(", ")}</li>}
        </ul>
      </section>

      <MohPanel rdhs={r.rdhs} />

      <div className="grid grid-cols-1 gap-4 2xl:grid-cols-2">
        <section className="card p-5">
          <div className="kicker mb-2">Who to contact</div>
          <ContactCard c={r.contact} fallback={`RDHS office, ${r.rdhs}`} />
          <div className="mt-3 border-t pt-3">
            <div className="mb-1 text-[11.5px] faint">If not acknowledged in {d.ack_hours} h, escalate to</div>
            {d.national.map((c) => <ContactCard key={c.office} c={c} fallback={c.office} compact />)}
          </div>
          <p className="mt-3 text-[11.5px] faint">Office numbers from official government pages, checked {d.contacts_checked_on ?? "–"}. Confirm each one by phone before real use; edit data/contacts/rdhs_contacts.json to correct or add numbers. Personal mobile numbers are never listed.</p>
        </section>

        <section className="card p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="kicker">Draft the alert message</div>
            <div className="seg">
              {(["email", "sms", "whatsapp", "telegram"] as const).map((c) => (
                <button key={c} aria-pressed={channel === c} onClick={() => setChannel(c)}>{c === "sms" ? "SMS" : c === "whatsapp" ? "WhatsApp" : c.charAt(0).toUpperCase() + c.slice(1)}</button>
              ))}
            </div>
          </div>
          <textarea className="mt-2 h-[190px] w-full rounded-lg border p-2.5 font-mono text-[11.5px]" style={{ borderColor: "#e4ded1", background: "#fffdf8" }} value={text} onChange={(e) => setText(e.target.value)} aria-label="Message draft" />
          <div className="mt-2 flex flex-wrap gap-2">
            <button className="btn" onClick={copy}>{copied ? "Copied" : "Copy"}</button>
            <a className="btn btn-primary" href={links[channel]} target="_blank" rel="noreferrer" onClick={() => act("message_shared", r.rdhs, { channel })}>
              Open in {channel === "email" ? "mail app" : channel === "sms" ? "messages" : channel === "whatsapp" ? "WhatsApp" : "Telegram"}
            </a>
          </div>
          <p className="mt-2 text-[11.5px] faint">Opens your own app with the text filled in; you choose the recipient and press send. Format follows the proposal: tier, rule, top three reasons and data age.</p>
          <TeamSend rdhs={r.rdhs} sending={d.sending} onDone={reload} />
        </section>
      </div>

      <div className="grid grid-cols-1 gap-4 2xl:grid-cols-2">
        <section className="card p-5">
          <div className="kicker mb-2">This week&apos;s decisions</div>
          <ul className="space-y-2 text-[13px]">
            {d.decisions.map((x) => {
              const done = r.checklist_done.includes(x.key);
              return (
                <li key={x.key}>
                  <label className="flex cursor-pointer gap-2.5">
                    <input type="checkbox" checked={done} disabled={done} onChange={() => act("checklist", r.rdhs, { key: x.key, label: x.label })} className="mt-0.5 accent-[#2f5d3a]" />
                    <span className={done ? "muted line-through" : ""}>{x.label}</span>
                  </label>
                </li>
              );
            })}
          </ul>
          <p className="mt-2 text-[11.5px] faint">Decisions stay with the health office. LeptoWatch never assesses an individual or recommends a treatment.</p>
        </section>
        <section className="card p-5">
          <div className="kicker mb-2">After the window: was it right?</div>
          <p className="text-[12.5px] muted">Recording the outcome feeds the miss log and the false-alarm count, so every office can see how often alerts for its district came true.</p>
          <div className="mt-2 flex flex-wrap gap-2">
            {[["surge", "Surge happened"], ["false_alarm", "False alarm"], ["unclear", "Too early to tell"]].map(([k, l]) => (
              <button key={k} className="btn" onClick={() => act("outcome", r.rdhs, { outcome: k })}>{l}</button>
            ))}
          </div>
          <div className="mt-3 space-y-1 text-[12px]">
            {r.events.slice().reverse().map((e, i) => (
              <div key={i} className="flex justify-between gap-2"><span>{ACTION_LABEL[e.action] ?? e.action}{e.detail?.channel ? ` ${e.detail.channel}` : ""}{e.detail?.outcome ? `: ${e.detail.outcome.replace("_", " ")}` : ""}</span><span className="faint">{e.at.replace("T", " ").slice(5, 16)}</span></div>
            ))}
          </div>
        </section>
      </div>
    </div>
  );
}

function DryRunBox({ rdhs, onDone }: { rdhs: string; onDone: () => void }) {
  const [r, setR] = useState<DryRun | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const go = async () => {
    setErr(null);
    try { setR(await v2.dryRun(rdhs)); onDone(); } catch (e) { setErr(String((e as Error).message ?? e)); }
  };
  return (
    <div className="mt-2 rounded-lg border px-3 py-2 text-[12px]" style={{ borderColor: "#e4ded1", background: "#faf7f0" }}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span><b>Dry run:</b> show exactly what the team-group message would say. Nothing is sent.</span>
        <button className="btn" onClick={go}>Preview (send nothing)</button>
      </div>
      {err && <div className="mt-1" style={{ color: "var(--t-warning)" }}>{err}</div>}
      {r && (
        <div className="mt-2 space-y-2">
          <div className="font-medium">Nothing was sent · network calls: {r.network_calls} · {r.audience}</div>
          {r.channels.map((c) => (
            <div key={c.channel}>
              <div className="faint">{c.channel === "telegram" ? "Telegram" : "Email"} to {c.to}{c.configured ? "" : " (not configured here)"}{c.subject ? ` · subject: ${c.subject}` : ""}{c.button ? ` · button: ${c.button}` : ""}</div>
              <pre className="mt-0.5 max-h-40 overflow-auto whitespace-pre-wrap rounded-md p-2 text-[11.5px]" style={{ background: "#fffdf8", border: "1px solid #eee7da" }}>{c.text}</pre>
            </div>
          ))}
          <div className="faint">If nobody presses Acknowledge within {r.escalation_after_hours} h, one escalation follows:</div>
          <pre className="whitespace-pre-wrap rounded-md p-2 text-[11.5px]" style={{ background: "#fffdf8", border: "1px solid #eee7da" }}>{r.escalation_text}</pre>
        </div>
      )}
    </div>
  );
}

function TeamSend({ rdhs, sending, onDone }: { rdhs: string; sending?: RespondDesk["sending"]; onDone: () => void }) {
  const [msg, setMsg] = useState<string | null>(null);
  if (!sending?.enabled) return <><p className="mt-1 text-[11.5px] faint">Team rehearsal sending is off on this server (set the LW_TEAM_* variables on the team laptop to send to the team&apos;s own Telegram group or mailbox).</p><DryRunBox rdhs={rdhs} onDone={onDone} /></>;
  const go = async () => {
    setMsg("Sending…");
    try {
      const r = await v2.sendTeam(rdhs);
      setMsg(r.sent.length ? `Sent to the team group by ${r.sent.map((x) => x.channel).join(" and ")}${sending.dry_run ? " (dry run)" : ""}.${r.errors.length ? " " + r.errors.join("; ") : ""}` : r.errors.join("; "));
      onDone();
    } catch (e) { setMsg(String((e as Error).message ?? e)); }
  };
  return (
    <div className="mt-2 rounded-lg border px-3 py-2 text-[12px]" style={{ borderColor: "#d9e3d3", background: "#f1f5ee" }}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span><b>Rehearsal:</b> send to our own team group ({[sending.telegram && "Telegram", sending.email && "email"].filter(Boolean).join(" + ")}) with an Acknowledge button; 48 h without it sends one escalation.</span>
        <button className="btn" onClick={go}>Send to team group</button>
      </div>
      {msg && <div className="mt-1 muted">{msg}</div>}
      <DryRunBox rdhs={rdhs} onDone={onDone} />
    </div>
  );
}

function MohPanel({ rdhs }: { rdhs: string }) {
  const [m, setM] = useState<MohRanking | null>(null);
  const [all, setAll] = useState(false);
  useEffect(() => { v2.moh(rdhs).then(setM).catch(() => setM(null)); }, [rdhs]);  // District remounts per area (key)
  if (!m || m.status === "missing") return null;
  const ranked = m.status === "ranked";
  const list = all ? m.areas : m.areas.slice(0, 5);
  return (
    <section className="card p-5">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <div className="kicker">Where to go first: MOH areas in {rdhs}</div>
        <span className="text-[11.5px] faint">{m.n ?? m.areas.length} official MOH areas</span>
      </div>
      {ranked ? (
        <table className="mt-2 w-full text-[12.5px]">
          <thead><tr className="faint text-left"><th className="py-1 font-normal">#</th><th className="font-normal">MOH area</th><th className="text-right font-normal">People on farmland</th><th className="text-right font-normal">Soil vs usual</th><th className="text-right font-normal">Share of district exposure</th></tr></thead>
          <tbody>
            {list.map((a, i) => (
              <tr key={a.moh} className="border-t" style={{ borderColor: "#eee7da" }}>
                <td className="py-1 tnum">{i + 1}</td><td>{a.moh}</td>
                <td className="text-right tnum">{a.pop_on_cropland?.toLocaleString() ?? "–"}</td>
                <td className="text-right tnum">{a.soil_anom_z == null ? "–" : `${a.soil_anom_z > 0 ? "+" : ""}${a.soil_anom_z.toFixed(1)} SD`}{a.soil_source && a.soil_source !== "MOH area" && <span className="ml-1 text-[10.5px] faint" title="No ERA5-Land land cell inside this small coastal area">({a.soil_source})</span>}</td>
                <td className="text-right tnum">{a.score != null ? pct(a.score / (m.areas.reduce((s, x) => s + (x.score ?? 0), 0) || 1)) : "–"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : (
        <div className="mt-2 text-[12.5px]">
          <div className="flex flex-wrap gap-1.5">{list.map((a) => <span key={a.moh} className="rounded-full px-2.5 py-0.5" style={{ background: "#f4efe4" }}>{a.moh}</span>)}</div>
          <p className="mt-2 muted">Ranking not computed yet on this server: the boundaries are official (344 MOH areas), the population and farmland layers come from an Earth Engine script run on the team laptop.</p>
        </div>
      )}
      {m.areas.length > 5 && <button className="mt-2 text-[12px] underline" onClick={() => setAll((x) => !x)}>{all ? "Show top 5" : `Show all ${m.areas.length}`}</button>}
      <p className="mt-2 text-[11.5px] faint">{m.note ?? ""} Use it to decide which MOH offices to call first; the alert itself stays at district level.</p>
    </section>
  );
}

function Mini({ l, v }: { l: string; v: string }) {
  return (
    <div className="rounded-xl px-3 py-2" style={{ background: "#f4efe4" }}>
      <div className="text-[11px] muted">{l}</div>
      <div className="serif tnum text-[22px] font-semibold leading-tight">{v}</div>
    </div>
  );
}

function ContactCard({ c, fallback, compact }: { c?: Contact; fallback: string; compact?: boolean }) {
  if (!c) return <p className="text-[12.5px] muted">{fallback}: no contact on file.</p>;

  const phones = Array.isArray(c.phones) ? c.phones : [];
  const sources = Array.isArray(c.sources) ? c.sources : [];
  const office = c.office || fallback;

  return (
    <div className={compact ? "text-[12.5px]" : "text-[13px]"}>
      <div className="flex flex-wrap items-center gap-2">
        <b>{office}</b>
        <span className="chip" style={{ background: "#fbf3df", color: "#8a5a12", fontSize: 10.5, height: 18 }}>
          {c.verified ? "verified" : "verify before use"}
        </span>
      </div>

      {phones.length ? (
        <ul className="mt-1 space-y-0.5">
          {phones.map((p) => (
            <li key={p.label + p.number} className="flex justify-between gap-2">
              <span className="muted">{p.label}</span>
              {p.number.startsWith("+") ? (
                <a className="tnum underline" style={{ color: "var(--accent)" }} href={`tel:${p.number.replace(/\s/g, "")}`}>
                  {p.number}
                </a>
              ) : (
                <span>{p.number}</span>
              )}
            </li>
          ))}
          {c.fax && <li className="flex justify-between gap-2"><span className="muted">Fax</span><span className="tnum">{c.fax}</span></li>}
          {c.email && <li className="flex justify-between gap-2"><span className="muted">Email</span><a className="underline" href={`mailto:${c.email}`}>{c.email}</a></li>}
        </ul>
      ) : (
        <p className="mt-1 text-[12px] muted">{c.note ?? "No official number found online yet."}</p>
      )}

      {c.note && phones.length > 0 && <p className="mt-1 text-[11.5px]" style={{ color: "#8a5a12" }}>{c.note}</p>}

      {!compact && sources.length > 0 && (
        <div className="mt-1 text-[11px] faint">
          Source: {sources.map((s, i) => (
            <a key={s} href={s} target="_blank" rel="noreferrer" className="underline">
              {i ? ", " : ""}{new URL(s).hostname}
            </a>
          ))}
        </div>
      )}
    </div>
  );
}
// ------------------------------------------------------------------ national view
function NationalView({ d, counts, onOpen, act }: { d: RespondDesk; counts: Record<string, number>; onOpen: (r: string) => void; act: (a: string, rdhs: string | null, detail?: Record<string, string>) => Promise<void> }) {
  return (
    <section className="card overflow-hidden">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b px-4 py-2.5">
        <span className="kicker">All districts on alert · where to send extra support</span>
        <span className="flex gap-3 text-[12px]">
          {Object.entries(STATE).map(([k, s]) => <span key={k} className="flex items-center gap-1"><StateChip s={k} /> {counts[k] ?? 0}</span>)}
        </span>
      </div>
      <table className="w-full text-[12.5px]">
        <thead><tr className="text-left faint"><th className="px-4 py-1.5 font-medium">District</th><th className="font-medium">Tier</th><th className="text-right font-medium">Chance</th><th className="px-3 text-right font-medium">Expected</th><th className="font-medium">Other diseases</th><th className="font-medium">Status</th><th className="font-medium">Office line</th><th /></tr></thead>
        <tbody>
          {d.rows.map((r) => (
            <tr key={r.rdhs} className="border-t">
              <td className="px-4 py-1.5 font-medium">{r.rdhs}</td>
              <td><TierChip tier={r.model_tier} size="sm" /></td>
              <td className="text-right tnum">{pct(r.pE)}</td>
              <td className="px-3 text-right tnum">{num(r.lo)}–{num(r.hi)}</td>
              <td className="muted">{r.other_diseases.length ? r.other_diseases.map((k) => k.replace("_", " ")).join(", ") : "–"}</td>
              <td><StateChip s={r.state} overdue={d.overdue && r.state === "new"} /></td>
              <td className="tnum">{r.contact?.phones?.find((p) => p.number.startsWith("+"))?.number ?? <span className="faint">to add</span>}</td>
              <td className="pr-4 text-right">
                <button className="btn" onClick={() => onOpen(r.rdhs)}>Open</button>
                {r.state === "new" && d.overdue && <button className="btn ml-1" onClick={() => act("escalate", r.rdhs, { to: "Epidemiology Unit", reason: "not acknowledged in time" })}>Escalate</button>}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

// ------------------------------------------------------------------ audit log and ledger
function AuditLog({ d }: { d: RespondDesk }) {
  return (
    <section className="card p-5">
      <div className="kicker mb-2">Audit log: who did what, when</div>
      {d.log.length === 0 ? <p className="text-[13px] muted">No actions yet this week.</p> : (
        <table className="w-full text-[12px]">
          <tbody>
            {d.log.slice(0, 12).map((e, i) => (
              <tr key={i} className="border-t first:border-t-0">
                <td className="py-1 pr-2 faint tnum whitespace-nowrap">{e.at.replace("T", " ").slice(0, 16)}</td>
                <td className="pr-2">{e.rdhs ?? "–"}</td>
                <td className="pr-2">{ACTION_LABEL[e.action] ?? e.action}{e.detail?.channel ? ` ${e.detail.channel}` : ""}{e.detail?.label ? `: ${e.detail.label.slice(0, 48)}…` : ""}{e.detail?.outcome ? `: ${e.detail.outcome.replace("_", " ")}` : ""}</td>
                <td className="faint">{e.simulated ? "demo" : ""}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}

function Ledger({ d, reload }: { d: RespondDesk; reload: () => void }) {
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const commit = async () => {
    setBusy(true);
    try {
      const r = await v2.commitLedger();
      setMsg(r.already_committed ? "This week is already committed." : "Committed: this week's forecasts are now fixed in the chain.");
      reload();
    } catch (e) {
      setMsg(String((e as Error).message));
    } finally {
      setBusy(false);
    }
  };
  const short = useMemo(() => (h: string) => `${h.slice(0, 8)}…${h.slice(-4)}`, []);
  return (
    <section className="card p-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="kicker">Forecast ledger</div>
        <span className="chip" style={{ background: d.ledger.valid ? "var(--accent-soft)" : "#f6e3dc", color: d.ledger.valid ? "var(--accent)" : "#9b3b1e" }}>{d.ledger.count === 0 ? "empty" : d.ledger.valid ? `chain intact · ${d.ledger.count}` : "chain broken"}</span>
      </div>
      <p className="mt-1 text-[12.5px] muted">Each Monday&apos;s forecasts are committed with a SHA-256 hash that includes the previous entry, before the cases are known. Changing any past forecast breaks the chain, so the record can be trusted.</p>
      <button className="btn btn-primary mt-2" onClick={commit} disabled={busy}>{busy ? "Committing…" : "Commit this week's forecasts"}</button>
      {msg && <div className="mt-1 text-[12px] muted">{msg}</div>}
      <ul className="mt-3 space-y-1.5 text-[12px]">
        {d.ledger.entries.map((e) => (
          <li key={e.hash} className="ev-fade rounded-lg px-3 py-1.5" style={{ background: "#f4efe4" }}>
            <div className="flex justify-between"><b>Issue {fmtDate(e.issue_week)}</b><span className="faint">{e.alerts} alerts · {e.n} districts</span></div>
            <div className="font-mono text-[11px] faint">hash {short(e.hash)} ← prev {short(e.prev_hash)}</div>
          </li>
        ))}
      </ul>
    </section>
  );
}

function UserPromise({ d }: { d: RespondDesk }) {
  const items = [
    ["Monday, every week", "Outlook, bulletin and alert drafts ready at the start of the working week."],
    ["Acknowledge or escalate", `Alerts wait ${d.ack_hours} h for the Regional Epidemiologist, then go to the Epidemiology Unit.`],
    ["Reasons and data age", "Every alert says why, and how old each input is; stale inputs say Unverified."],
    ["Works offline", "Runs on a laptop from saved data; the bulletin prints on one page."],
    ["Aggregate data only", "Weekly counts per district from public reports; no names, no individual records."],
    ["Decisions stay local", d.scope],
    ["Every forecast on record", "The ledger fixes each forecast before the cases arrive; outcomes are logged."],
    ["Planned next", "Sinhala and Tamil messages, and a real-user check with a Regional Epidemiologist."],
  ];
  return (
    <section className="card p-5">
      <div className="kicker mb-3">What the user can rely on</div>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {items.map(([t, b]) => (
          <div key={t} className="rounded-xl px-3.5 py-3 text-[12.5px]" style={{ background: "#f4efe4" }}>
            <div className="mb-0.5 font-semibold" style={{ color: "var(--accent)" }}>{t}</div>{b}
          </div>
        ))}
      </div>
    </section>
  );
}
