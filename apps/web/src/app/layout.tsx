import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "LeptoWatch", template: "%s · LeptoWatch" },
  description:
    "Weekly leptospirosis early warning for Sri Lanka's 26 RDHS areas: surge forecasts 3 to 5 weeks ahead from case reports and rainfall. Research prototype, not approved for operational use.",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html
      lang="en"
      className="h-full antialiased dark"
    >
      <body className="min-h-full bg-background font-sans text-foreground">{children}</body>
    </html>
  );
}
