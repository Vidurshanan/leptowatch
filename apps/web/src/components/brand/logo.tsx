import { useId } from "react";

/* LeptoWatch mark (team design, v12): a shield (protection, early warning) cut by a water wave (flooding, paddy water,
   where exposure happens). Drawn as a vector so it stays sharp at any size; the same drawing is app/icon.svg,
   public/logo.svg and the PNG exports in public/brand/. */
const SHIELD = "M243 75C287 110 340 127 394 134L394 215C390 310 330 380 245 421C160 380 100 310 96 215L96 134C146 127 199 110 243 75Z";

export function LogoMark({ size = 28, title = "LeptoWatch" }: { size?: number; title?: string }) {
  const id = useId().replace(/[^a-zA-Z0-9_-]/g, "");
  return (
    <svg width={size} height={size} viewBox="52 57 380 380" role="img" aria-label={title}>
      <defs>
        <linearGradient id={`${id}r`} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#1f7a38" /><stop offset="1" stopColor="#0d4f25" />
        </linearGradient>
        <linearGradient id={`${id}w`} x1="0" y1="0" x2="1" y2="0">
          <stop offset="0" stopColor="#3f9a2f" /><stop offset=".55" stopColor="#6fb83a" /><stop offset="1" stopColor="#4f9e2e" />
        </linearGradient>
        <linearGradient id={`${id}b`} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#2a8a3a" /><stop offset="1" stopColor="#0d5326" />
        </linearGradient>
        <mask id={`${id}s`} maskUnits="userSpaceOnUse" x="0" y="0" width="500" height="500">
          <path d={SHIELD} fill="#fff" stroke="#fff" strokeWidth="24" strokeLinejoin="miter" strokeMiterlimit="8" />
        </mask>
        <mask id={`${id}a`} maskUnits="userSpaceOnUse" x="0" y="0" width="500" height="500">
          <path d="M40 40H460V270C340 272 300 292 255 316C215 338 170 338 40 334Z" fill="#fff" />
        </mask>
      </defs>
      <path d={SHIELD} fill="none" stroke={`url(#${id}r)`} strokeWidth="24" strokeLinejoin="miter" strokeMiterlimit="8" mask={`url(#${id}a)`} />
      <g mask={`url(#${id}s)`}>
        <path d="M112 345C170 352 215 350 255 328C300 302 340 286 420 282L420 304C360 306 330 318 300 336C260 362 235 388 200 388C170 388 145 372 118 350Z" fill={`url(#${id}w)`} />
        <path d="M165 412C215 406 245 392 277 369C316 341 350 324 420 320L420 460L165 460Z" fill={`url(#${id}b)`} />
      </g>
    </svg>
  );
}

export function Wordmark({ sub = true }: { sub?: boolean }) {
  return (
    <div className="flex items-center gap-2.5">
      <LogoMark size={34} />
      <div className="leading-tight">
        <div className="serif text-[19px] font-semibold tracking-tight">LeptoWatch</div>
        {sub && <div className="text-[11px] faint">Leptospirosis early warning · Sri Lanka</div>}
      </div>
    </div>
  );
}
