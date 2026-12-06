import { TIER_COLOR, TIER_LABEL, TIER_TEXT } from "./tiers";

export function TierChip({ tier, size = "md" }: { tier: string; size?: "sm" | "md" }) {
  const hatched = tier === "Unverified";
  return (
    <span
      className="chip"
      style={{
        background: hatched
          ? "repeating-linear-gradient(135deg, #e2d6b4 0 4px, #f3ecd8 4px 8px)"
          : TIER_COLOR[tier] ?? TIER_COLOR.None,
        color: TIER_TEXT[tier] ?? "var(--ink)",
        border: hatched ? "1px solid #b9ab84" : "1px solid transparent",
        height: size === "sm" ? 20 : 24,
        fontSize: size === "sm" ? 11 : 12,
      }}
    >
      {TIER_LABEL[tier] ?? tier}
    </span>
  );
}
