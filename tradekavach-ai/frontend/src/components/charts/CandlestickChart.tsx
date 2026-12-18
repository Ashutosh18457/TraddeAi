"use client";

import { useState } from "react";

export interface CandlePoint {
  label: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume?: number;
}

interface CandlestickChartProps {
  candles: CandlePoint[];
  showSma?: boolean;
  showEma?: boolean;
  provenanceLabel: string;
}

export function CandlestickChart({
  candles,
  showSma = true,
  showEma = false,
  provenanceLabel,
}: CandlestickChartProps) {
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);

  if (!candles || candles.length === 0) {
    return (
      <div className="flex h-72 items-center justify-center rounded-xl border border-dashed border-tk-border bg-tk-surface px-4 text-center text-xs text-tk-muted">
        No trade executions or chart series loaded. Upload a tradebook or select a trade to inspect OHLC progression.
      </div>
    );
  }

  const w = 720;
  const h = 290;
  const padL = 62;
  const padR = 18;
  const padT = 20;
  const padB = 34;

  const highs = candles.map((c) => c.high);
  const lows = candles.map((c) => c.low);
  const minPrice = Math.min(...lows);
  const maxPrice = Math.max(...highs);
  const span = Math.max(1, maxPrice - minPrice);

  const plotW = w - padL - padR;
  const plotH = h - padT - padB;
  const stepX = plotW / Math.max(1, candles.length);
  const bodyW = Math.min(26, Math.max(6, stepX * 0.56));

  const xCenter = (i: number) => padL + i * stepX + stepX / 2;
  const yPos = (p: number) => padT + ((maxPrice - p) / span) * plotH;

  // Deterministic SMA(3) and EMA(3) over closes
  const smaPoints = candles.map((_, i) => {
    const start = Math.max(0, i - 2);
    const slice = candles.slice(start, i + 1);
    const avg = slice.reduce((acc, c) => acc + c.close, 0) / slice.length;
    return `${xCenter(i).toFixed(1)},${yPos(avg).toFixed(1)}`;
  });

  const k = 2 / (3 + 1);
  let prevEma = candles[0].close;
  const emaPoints = candles.map((c, i) => {
    prevEma = i === 0 ? c.close : c.close * k + prevEma * (1 - k);
    return `${xCenter(i).toFixed(1)},${yPos(prevEma).toFixed(1)}`;
  });

  const activeCandle = hoverIdx !== null ? candles[hoverIdx] : candles[candles.length - 1];

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
        <div className="flex flex-wrap items-center gap-3 font-medium text-tk-text tabular-nums">
          <span className="text-tk-muted">{activeCandle.label}</span>
          <span>O: ₹{activeCandle.open.toLocaleString("en-IN")}</span>
          <span>H: ₹{activeCandle.high.toLocaleString("en-IN")}</span>
          <span>L: ₹{activeCandle.low.toLocaleString("en-IN")}</span>
          <span
            className={
              activeCandle.close >= activeCandle.open
                ? "text-tk-positive"
                : "text-tk-negative"
            }
          >
            C: ₹{activeCandle.close.toLocaleString("en-IN")}
          </span>
        </div>
        <span className="rounded-full border border-tk-border bg-tk-surface px-2.5 py-0.5 text-[10px] font-semibold text-tk-muted">
          {provenanceLabel}
        </span>
      </div>

      <svg viewBox={`0 0 ${w} ${h}`} className="h-72 w-full">
        {[0, 0.25, 0.5, 0.75, 1].map((frac) => {
          const y = padT + frac * plotH;
          const priceLbl = maxPrice - frac * span;
          return (
            <g key={frac}>
              <line x1={padL} y1={y} x2={w - padR} y2={y} stroke="#E8EDF3" />
              <text x={4} y={y + 4} fill="#78869A" fontSize="10">
                ₹{priceLbl.toLocaleString("en-IN", { maximumFractionDigits: 1 })}
              </text>
            </g>
          );
        })}

        {candles.map((c, i) => {
          const cx = xCenter(i);
          const up = c.close >= c.open;
          const color = up ? "#16A37B" : "#DC5260";
          const topY = yPos(Math.max(c.open, c.close));
          const botY = yPos(Math.min(c.open, c.close));
          const bodyH = Math.max(2, botY - topY);

          return (
            <g
              key={`${c.label}-${i}`}
              onMouseEnter={() => setHoverIdx(i)}
              onMouseLeave={() => setHoverIdx(null)}
              className="cursor-crosshair"
            >
              <line
                x1={cx}
                y1={yPos(c.high)}
                x2={cx}
                y2={yPos(c.low)}
                stroke={color}
                strokeWidth="1.5"
              />
              <rect
                x={cx - bodyW / 2}
                y={topY}
                width={bodyW}
                height={bodyH}
                rx="2"
                fill={color}
                opacity={hoverIdx === i ? 1 : 0.9}
              />
              {(i === 0 || i === candles.length - 1 || i % Math.max(1, Math.floor(candles.length / 5)) === 0) && (
                <text
                  x={cx}
                  y={h - 10}
                  textAnchor="middle"
                  fill="#78869A"
                  fontSize="9.5"
                >
                  {c.label}
                </text>
              )}
            </g>
          );
        })}

        {showSma && candles.length > 1 && (
          <polyline
            fill="none"
            stroke="#315FEA"
            strokeWidth="1.8"
            strokeLinecap="round"
            points={smaPoints.join(" ")}
          />
        )}
        {showEma && candles.length > 1 && (
          <polyline
            fill="none"
            stroke="#C97A16"
            strokeWidth="1.8"
            strokeDasharray="4 3"
            points={emaPoints.join(" ")}
          />
        )}
      </svg>
    </div>
  );
}
