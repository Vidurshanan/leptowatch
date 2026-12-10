import type { InputAge } from "@/lib/v2";
import { fmtDate } from "@/lib/v2";

const NAMES: Record<string, string> = {
  cases: "Case reports (WER)",
  rain: "Rainfall",
  soil: "Soil moisture",
  radar: "Radar paddy wetness",
};

export function Freshness({ inputs, compact = false }: { inputs: Record<string, InputAge>; compact?: boolean }) {
  const keys = ["cases", "rain", "soil", "radar"].filter((k) => inputs[k]);
  return (
    <div className="space-y-2">
      {keys.map((k) => {
        const v = inputs[k];
        const age = v.age_days;
        const frac = age === null ? 1 : Math.min(1, age / (v.limit_days * 2));
        const color = age === null ? "var(--ink-3)" : v.ok ? "var(--accent)" : "var(--t-advisory)";
        return (
          <div key={k} className="grid grid-cols-[132px_1fr_auto] items-center gap-3 text-[12.5px]">
            <div className="flex items-center gap-1.5">
              <span>{NAMES[k] ?? k}</span>
              {!v.used_by_model && <span className="faint text-[10.5px]">context</span>}
            </div>
            <div className="relative h-1.5 rounded-full" style={{ background: "#ebe5d8" }}>
              <div className="absolute left-0 top-0 h-1.5 rounded-full" style={{ width: `${Math.max(4, frac * 100)}%`, background: color }} />
              <div className="absolute top-[-3px] h-3 w-px" style={{ left: "50%", background: "var(--ink-3)" }} title={`limit ${v.limit_days} days`} />
            </div>
            <div className="tnum text-right" style={{ color: v.ok ? "var(--ink-2)" : color, minWidth: compact ? 70 : 150 }}>
              {age === null ? "no data" : compact ? `${age} d` : `${age} days · to ${fmtDate(v.last, false)}`}
            </div>
          </div>
        );
      })}
      {!compact && (inputs.cases as InputAge & { note?: string })?.note && (
        <div className="text-[11px] muted">{(inputs.cases as InputAge & { note?: string }).note}</div>
      )}
      {!compact && <div className="text-[11px] faint">Tick = age limit. Inputs marked context are shown but not used by the model.</div>}
    </div>
  );
}
