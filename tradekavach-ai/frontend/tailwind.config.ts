import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./src/**/*.{js,ts,jsx,tsx,mdx}"],
  theme: {
    extend: {
      colors: {
        tk: {
          bg: "#FFFFFF",
          surface: "#F5F7FA",
          card: "#FFFFFF",
          text: "#182B49",
          muted: "#78869A",
          accent: "#315FEA",
          "accent-soft": "#EEF3FF",
          positive: "#16A37B",
          "positive-soft": "#E9F8F3",
          negative: "#DC5260",
          "negative-soft": "#FCEEEF",
          warning: "#C97A16",
          "warning-soft": "#FEF5E7",
          border: "#E8EDF3",
        },
      },
      boxShadow: {
        card: "0 1px 2px rgba(24, 43, 73, 0.04), 0 4px 12px rgba(24, 43, 73, 0.03)",
        elevated:
          "0 4px 16px rgba(24, 43, 73, 0.06), 0 12px 32px rgba(24, 43, 73, 0.05)",
      },
      fontFamily: {
        sans: [
          "-apple-system",
          "BlinkMacSystemFont",
          '"SF Pro Display"',
          '"SF Pro Text"',
          '"Segoe UI"',
          "Roboto",
          "Helvetica",
          "Arial",
          "sans-serif",
        ],
        mono: [
          '"SF Mono"',
          "ui-monospace",
          "SFMono-Regular",
          "Menlo",
          "Monaco",
          "Consolas",
          "monospace",
        ],
      },
    },
  },
  plugins: [],
};

export default config;
