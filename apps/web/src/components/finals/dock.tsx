"use client";

/* Icon dock: icons magnify with the pointer (strongest under it, easing off for neighbours).
   On click the icon settles back to normal size with a small bounce, then the page opens. */
import { usePathname, useRouter } from "next/navigation";
import { useRef, useState, type ReactNode } from "react";

type Item = { href: string; label: string; icon: ReactNode };

const S = { fill: "none", stroke: "currentColor", strokeWidth: 1.7, strokeLinecap: "round" as const, strokeLinejoin: "round" as const };

export const DOCK_ITEMS: Item[] = [
  {
    href: "/how", label: "How it works",
    icon: (<svg viewBox="0 0 24 24" {...S}><rect x="2.5" y="4" width="6" height="5" rx="1.5" /><rect x="15.5" y="4" width="6" height="5" rx="1.5" /><rect x="9" y="15" width="6" height="5" rx="1.5" /><path d="M8.5 6.5h7M5.5 9v3.5c0 1 .8 2 2 2H9M18.5 9v3.5c0 1-.8 2-2 2H15" /></svg>),
  },
  {
    href: "/", label: "This week",
    icon: (<svg viewBox="0 0 24 24" {...S}><path d="M12 21s-6.5-5.6-6.5-11a6.5 6.5 0 0 1 13 0c0 5.4-6.5 11-6.5 11z" /><circle cx="12" cy="10" r="2.4" /></svg>),
  },
  {
    href: "/proof", label: "Proof",
    icon: (<svg viewBox="0 0 24 24" {...S}><path d="M4 20V4M4 20h16" /><path d="M7.5 15l3.5-4 3 2.5 5-6.5" /><circle cx="19" cy="7" r="1" fill="currentColor" /></svg>),
  },
  {
    href: "/simulator", label: "Forecast Simulator",
    icon: (<svg viewBox="0 0 24 24" {...S}><path d="M4 18.5h16" /><path d="M5 15c2.5 0 3-6 5.5-6s2.5 4 4.5 4 2.5-5 4-5" /><path d="M5 15c2.5 0 3-3 5.5-3s2.5 2 4.5 2 2.5-2.5 4-2.5" strokeDasharray="1.6 2" /><circle cx="10.5" cy="9" r="1" fill="currentColor" /></svg>),
  },
  {
    href: "/evidence", label: "Evidence",
    icon: (<svg viewBox="0 0 24 24" {...S}><circle cx="10.5" cy="10.5" r="6.5" /><path d="M15.3 15.3L20.5 20.5" /><path d="M7.5 12.5v-2M10.5 12.5V8M13.5 12.5v-3.2" /></svg>),
  },
  {
    href: "/data", label: "Data",
    icon: (<svg viewBox="0 0 24 24" {...S}><ellipse cx="11" cy="5.5" rx="7" ry="2.5" /><path d="M4 5.5v11c0 1.4 3.1 2.5 7 2.5" /><path d="M18 5.5V10M4 11c0 1.4 3.1 2.5 7 2.5" /><path d="M18 13.5c-1.6 2-2.5 3.3-2.5 4.4a2.5 2.5 0 0 0 5 0c0-1.1-.9-2.4-2.5-4.4z" /></svg>),
  },
  {
    href: "/bulletin", label: "Weekly bulletin",
    icon: (<svg viewBox="0 0 24 24" {...S}><path d="M6 3.5h8.5L19 8v12.5H6z" /><path d="M14.5 3.5V8H19" /><path d="M9 12h7M9 15h7M9 18h4.5" /></svg>),
  },
  {
    href: "/respond", label: "Response desk",
    icon: (<svg viewBox="0 0 24 24" {...S}><path d="M4 10v4a1 1 0 0 0 1 1h2l6 4V5L7 9H5a1 1 0 0 0-1 1z" /><path d="M16.5 9a4 4 0 0 1 0 6M19 6.5a7.5 7.5 0 0 1 0 11" /></svg>),
  },
  {
    href: "/diseases", label: "Other diseases",
    icon: (<svg viewBox="0 0 24 24" {...S}><circle cx="12" cy="12" r="4.2" /><path d="M12 2.8v3M12 18.2v3M2.8 12h3M18.2 12h3M5.5 5.5l2.1 2.1M16.4 16.4l2.1 2.1M18.5 5.5l-2.1 2.1M7.6 16.4l-2.1 2.1" /><circle cx="10.6" cy="11" r=".9" fill="currentColor" /><circle cx="13.3" cy="13" r=".9" fill="currentColor" /></svg>),
  },
];

const BASE = 38;       // icon tile size, px
const GROW = 0.62;     // extra size right under the pointer (1.62x)
const REACH = 120;     // px over which neighbours are affected

export function Dock() {
  const router = useRouter();
  const pathname = usePathname();
  const refs = useRef<(HTMLAnchorElement | null)[]>([]);
  const [scales, setScales] = useState<number[]>(() => DOCK_ITEMS.map(() => 1));
  const [launching, setLaunching] = useState<string | null>(null);

  const onMove = (e: React.MouseEvent) => {
    if (launching) return;
    setScales(refs.current.map((el) => {
      if (!el) return 1;
      const r = el.getBoundingClientRect();
      const d = Math.abs(e.clientX - (r.left + r.width / 2));
      const k = Math.max(0, 1 - d / REACH);
      return 1 + GROW * Math.sin((k * Math.PI) / 2) ** 2;
    }));
  };
  const reset = () => setScales(DOCK_ITEMS.map(() => 1));

  const open = (e: React.MouseEvent, href: string) => {
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return; // let new-tab clicks through
    e.preventDefault();
    const reduce = typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reduce) { router.push(href); return; }
    setLaunching(href);
    reset();
    router.prefetch(href);
    window.setTimeout(() => { router.push(href); setLaunching(null); }, 380);
  };

  return (
    <nav className="lw-dock" aria-label="Sections" onMouseMove={onMove} onMouseLeave={reset}>
      {DOCK_ITEMS.map((it, i) => {
        const top = Math.max(...scales);
        const active = it.href === "/" ? pathname === "/" : pathname.startsWith(it.href);
        const s = scales[i];
        return (
          <a
            key={it.href}
            href={it.href}
            ref={(el) => { refs.current[i] = el; }}
            onClick={(e) => open(e, it.href)}
            aria-current={active ? "page" : undefined}
            aria-label={it.label}
            className={`lw-dock-item${launching === it.href ? " launch" : ""}${s > 1.3 && s === top ? " show-label" : ""}`}
            style={{ width: BASE * s, height: BASE * s }}
          >
            <span className="lw-dock-tile">{it.icon}</span>
            <span className="lw-dock-label" role="tooltip">{it.label}</span>
            <span className="lw-dock-dot" aria-hidden />
          </a>
        );
      })}
    </nav>
  );
}
