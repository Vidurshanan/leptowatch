"use client";

import { useEffect, useMemo, useState } from "react";

type Feature = { properties: { rdhs: string }; geometry: { type: string; coordinates: number[][][] | number[][][][] } };
type Shape = { rdhs: string; d: string; cx: number; cy: number };

export type MapCell = { fill: string; hatch?: boolean; ring?: boolean; title?: string };

// Bounds of Sri Lanka (lon 79.5-82.0, lat 5.85-9.9); equirectangular with cos(lat) correction.
const LON0 = 79.5, LON1 = 81.95, LAT0 = 5.85, LAT1 = 9.9;
const K = Math.cos((7.8 * Math.PI) / 180);
const W = 300;
const H = Math.round((W * (LAT1 - LAT0)) / ((LON1 - LON0) * K));

function project([lon, lat]: number[]): [number, number] {
  return [((lon - LON0) / (LON1 - LON0)) * W, ((LAT1 - lat) / (LAT1 - LAT0)) * H];
}

let cache: Shape[] | null = null;
async function loadShapes(): Promise<Shape[]> {
  if (cache) return cache;
  const gj = await (await fetch("/rdhs.geojson")).json();
  cache = (gj.features as Feature[]).map((f) => {
    const polys = (f.geometry.type === "Polygon" ? [f.geometry.coordinates] : f.geometry.coordinates) as number[][][][];
    let d = "";
    let sx = 0, sy = 0, n = 0, best = 0, bx = 0, by = 0;
    for (const poly of polys) {
      for (const ring of poly) {
        ring.forEach((pt, i) => {
          const [x, y] = project(pt);
          d += `${i ? "L" : "M"}${x.toFixed(1)},${y.toFixed(1)}`;
        });
        d += "Z";
      }
      // label at the centroid of the largest outer ring
      const outer = poly[0];
      if (outer.length > best) {
        best = outer.length;
        sx = 0; sy = 0; n = 0;
        outer.forEach((pt) => { const [x, y] = project(pt); sx += x; sy += y; n++; });
        bx = sx / n; by = sy / n;
      }
    }
    return { rdhs: f.properties.rdhs, d, cx: bx, cy: by };
  });
  return cache;
}

export function SriLankaMap({
  cells,
  selected,
  onSelect,
  height = 560,
  showLabels = false,
}: {
  cells: Record<string, MapCell>;
  selected?: string | null;
  onSelect?: (rdhs: string) => void;
  height?: number;
  showLabels?: boolean;
}) {
  const [shapes, setShapes] = useState<Shape[] | null>(cache);
  const [hover, setHover] = useState<string | null>(null);
  useEffect(() => {
    if (!shapes) loadShapes().then(setShapes).catch(() => setShapes([]));
  }, [shapes]);
  const ordered = useMemo(() => {
    if (!shapes) return [];
    // draw the selected/hovered area last so its outline sits on top
    return [...shapes].sort((a, b) => Number(a.rdhs === selected || a.rdhs === hover) - Number(b.rdhs === selected || b.rdhs === hover));
  }, [shapes, selected, hover]);

  return (
    <svg viewBox={`-6 -6 ${W + 12} ${H + 12}`} style={{ height, width: "auto", maxWidth: "100%", display: "block" }} role="img" aria-label="Map of the 26 RDHS areas of Sri Lanka">
      <defs>
        <pattern id="lw-hatch" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
          <rect width="6" height="6" fill="#f3ecd8" fillOpacity={0.35} />
          <line x1="0" y1="0" x2="0" y2="6" stroke="#8b7d55" strokeWidth="1.6" />
        </pattern>
      </defs>
      {ordered.map((s) => {
        const c = cells[s.rdhs];
        const isSel = s.rdhs === selected;
        const isHover = s.rdhs === hover;
        return (
          <g key={s.rdhs} onClick={() => onSelect?.(s.rdhs)} onMouseEnter={() => setHover(s.rdhs)} onMouseLeave={() => setHover(null)} style={{ cursor: onSelect ? "pointer" : "default" }}>
            <title>{c?.title ?? s.rdhs}</title>
            <path d={s.d} fill={c?.fill ?? "var(--t-none)"} stroke="#fffdf8" strokeWidth={0.9} strokeLinejoin="round" />
            {c?.hatch && <path d={s.d} fill="url(#lw-hatch)" opacity={0.6} stroke="none" />}
            {c?.ring && <path d={s.d} fill="none" stroke="var(--surge)" strokeWidth={2.2} strokeDasharray="0" opacity={0.9} />}
            {(isSel || isHover) && <path d={s.d} fill="none" stroke="var(--ink)" strokeWidth={isSel ? 2.4 : 1.4} />}
          </g>
        );
      })}
      {showLabels && shapes?.map((s) => (
        <text key={`l-${s.rdhs}`} x={s.cx} y={s.cy} textAnchor="middle" fontSize={6.5} fill="var(--ink-2)" style={{ pointerEvents: "none" }}>
          {s.rdhs}
        </text>
      ))}
    </svg>
  );
}
