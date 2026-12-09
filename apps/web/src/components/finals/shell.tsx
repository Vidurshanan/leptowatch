"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { API_BASE_URL } from "@/lib/api";
import { Dock } from "./dock";
import { Wordmark } from "@/components/brand/logo";


export function FinalsShell({ children }: { children: React.ReactNode }) {
  const [api, setApi] = useState<"checking" | "online" | "offline">("checking");
  useEffect(() => {
    let alive = true;
    const ping = () =>
      fetch(`${API_BASE_URL}/api/v2/ping`, { cache: "no-store" })
        .then((r) => alive && setApi(r.ok ? "online" : "offline"))
        .catch(() => alive && setApi("offline"));
    ping();
    const id = setInterval(ping, 30000);
    return () => { alive = false; clearInterval(id); };
  }, []);

  return (
    <div className="lw">
      <header className="no-print sticky top-0 z-20 border-b" style={{ background: "rgba(246,243,236,0.92)", backdropFilter: "blur(6px)" }}>
        <div className="relative mx-auto flex h-16 max-w-[1440px] items-center gap-6 px-6">
          <Link href="/" aria-label="LeptoWatch home"><Wordmark /></Link>
          <div className="absolute left-1/2 top-0 -translate-x-1/2"><Dock /></div>
          <div className="ml-auto flex items-center gap-4 text-[12px]">
            <span className="flex items-center gap-1.5 muted" title="Backend API status">
              <span className="inline-block h-2 w-2 rounded-full" style={{ background: api === "online" ? "var(--accent)" : api === "offline" ? "var(--t-warning)" : "var(--ink-3)" }} />
              {api === "online" ? "Live" : api === "offline" ? "API offline" : "Connecting"}
            </span>
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-[1440px] px-6 pb-10 pt-5">{children}</main>
      <footer className="no-print mx-auto max-w-[1440px] px-6 pb-6 text-[11px] faint">
        RootBotZ · ModelX 2.0 · Research prototype: population-level forecasts only, no individual assessment or treatment advice. Not approved for operational use.
      </footer>
    </div>
  );
}
