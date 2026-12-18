import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "TradeKavach AI — Institutional Trading Risk Intelligence Terminal",
  description:
    "Know Your Real P&L. Understand Your Mistakes. Protect Your Trading Discipline. Broker-independent TrueProfit accounting, behavioural diagnostics, RiskKavach guardrails, and OptionLens.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-tk-surface font-sans text-tk-text antialiased selection:bg-tk-accent/15 selection:text-tk-accent">
        {children}
      </body>
    </html>
  );
}
