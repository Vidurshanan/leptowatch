"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { API_BASE_URL } from "@/lib/api";

const TABS = [
  { href: "/", label: "This week" },
  { href: "/proof", label: "Proof" },
  { href: "/data", label: "Data" },
  { href: "/diseases", label: "Other diseases" },
];

function Logo() {
  return (
    <svg width="26" height="26" viewBox="0 0 26 26" aria-hidden>
      <circle cx="13" cy="13" r="12" fill="var(--accent)" />
      {/* a paddy shoot over a water line */}
      <path d="M13 19 C13 14 13 11 13 7" stroke="#f6f3ec" strokeWidth="1.8" fill="none" strokeLinecap="round" />
      <path d="M13 13 C10 12 8.5 10 8 7.5" stroke="#f6f3ec" strokeWidth="1.6" fill="none" strokeLinecap="round" />
      <path d="M13 11.5 C16 10.5 17.5 8.5 18 6.5" stroke="#f6f3ec" strokeWidth="1.6" fill="none" strokeLinecap="round" />
      <path d="M6.5 19.5 Q9.75 17.5 13 19.5 T19.5 19.5" stroke="#efbf45" strokeWidth="1.6" fill="none" strokeLinecap="round" />
    </svg>
  );
}

export function FinalsShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [api, setApi] = useState<"checking" | "online" | "offline">("checking");
  useEffect(() => {
    let alive = true;
    const ping = () =>
      fetch(`${API_BASE_URL}/api/health`, { cache: "no-store" })
        .then((r) => alive && setApi(r.ok ? "online" : "offline"))
        .catch(() => alive && setApi("offline"));
    ping();
    const id = setInterval(ping, 30000);
    return () => { alive = false; clearInterval(id); };
  }, []);

  return (
    <div className="lw">
      <header className="sticky top-0 z-20 border-b" style={{ background: "rgba(246,243,236,0.92)", backdropFilter: "blur(6px)" }}>
        <div className="mx-auto flex h-14 max-w-[1440px] items-center gap-6 px-6">
          <Link href="/" className="flex items-center gap-2.5">
            <Logo />
            <div className="leading-tight">
              <div className="serif text-[19px] font-semibold tracking-tight">LeptoWatch</div>
              <div className="text-[11px] faint">Leptospirosis early warning · Sri Lanka</div>
            </div>
          </Link>
          <nav className="seg ml-4" aria-label="Sections">
            {TABS.map((t) => {
              const active = t.href === "/" ? pathname === "/" : pathname.startsWith(t.href);
              return (
                <Link key={t.href} href={t.href} aria-current={active ? "page" : undefined}>
                  {t.label}
                </Link>
              );
            })}
          </nav>
          <div className="ml-auto flex items-center gap-4 text-[12px]">
            <span className="flex items-center gap-1.5 muted" title="Backend API status">
              <span className="inline-block h-2 w-2 rounded-full" style={{ background: api === "online" ? "var(--accent)" : api === "offline" ? "var(--t-warning)" : "var(--ink-3)" }} />
              {api === "online" ? "Live" : api === "offline" ? "API offline" : "Connecting"}
            </span>
            <Link href="/overview" className="faint hover:underline">Technical appendix</Link>
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-[1440px] px-6 pb-10 pt-5">{children}</main>
      <footer className="mx-auto max-w-[1440px] px-6 pb-6 text-[11px] faint">
        RootBotZ · ModelX 2.0 · Research prototype: population-level forecasts only, no individual assessment or treatment advice. Not approved for operational use.
      </footer>
    </div>
  );
}
