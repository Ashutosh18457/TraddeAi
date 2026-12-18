import { PayoffCurvePoint } from "@/lib/types";

export function PayoffChart({ points }: { points: PayoffCurvePoint[] }) {
  if (!points || points.length === 0) {
    return (
      <div className="flex h-60 items-center justify-center rounded-xl border border-dashed border-tk-border bg-tk-surface text-xs text-tk-muted">
        Run a Payoff or Strategy simulation to view the expiry payoff chart.
      </div>
    );
  }

  const w = 640;
  const h = 240;
  const padL = 62;
  const padR = 16;
  const padT = 18;
  const padB = 28;

  const minX = points[0].spot;
  const maxX = points[points.length - 1].spot;
  const spanX = Math.max(1, maxX - minX);

  const vals = [0];
  points.forEach((p) => {
    vals.push(p.expiry_pnl);
    if (p.theoretical_current_pnl !== null) vals.push(p.theoretical_current_pnl);
  });
  const minY = Math.min(...vals);
  const maxY = Math.max(...vals);
  const spanY = Math.max(100, maxY - minY);

  const xPos = (spot: number) => padL + ((spot - minX) / spanX) * (w - padL - padR);
  const yPos = (pnl: number) => padT + ((maxY - pnl) / spanY) * (h - padT - padB);

  const zeroY = yPos(0);
  const expPts = points
    .map((p) => `${xPos(p.spot).toFixed(1)},${yPos(p.expiry_pnl).toFixed(1)}`)
    .join(" ");
  const hasTheo = points.some((p) => p.theoretical_current_pnl !== null);
  const theoPts = hasTheo
    ? points
        .filter((p) => p.theoretical_current_pnl !== null)
        .map(
          (p) =>
            `${xPos(p.spot).toFixed(1)},${yPos(p.theoretical_current_pnl as number).toFixed(1)}`
        )
        .join(" ")
    : "";

  return (
    <div>
      <div className="mb-2 flex flex-wrap items-center gap-4 text-[11px] text-tk-muted">
        <span className="flex items-center gap-1.5 font-medium text-tk-text">
          <span className="h-2.5 w-2.5 rounded-full bg-tk-positive" />
          Expiry Settlement Payoff
        </span>
        {hasTheo && (
          <span className="flex items-center gap-1.5 font-medium text-tk-text">
            <span className="h-2.5 w-2.5 rounded-full bg-tk-accent" />
            Theoretical Current MTM (Constant IV)
          </span>
        )}
      </div>
      <svg viewBox={`0 0 ${w} ${h}`} className="h-60 w-full">
        {[0.25, 0.5, 0.75].map((f) => (
          <line
            key={f}
            x1={padL}
            y1={padT + f * (h - padT - padB)}
            x2={w - padR}
            y2={padT + f * (h - padT - padB)}
            stroke="#E8EDF3"
          />
        ))}
        <line
          x1={padL}
          y1={zeroY}
          x2={w - padR}
          y2={zeroY}
          stroke="#CBD5E1"
          strokeDasharray="4 4"
        />
        <text x={4} y={padT + 8} fill="#78869A" fontSize="10.5">
          ₹{maxY.toLocaleString("en-IN")}
        </text>
        <text x={4} y={zeroY + 4} fill="#78869A" fontSize="10.5">
          ₹0
        </text>
        <text x={4} y={h - padB} fill="#78869A" fontSize="10.5">
          ₹{minY.toLocaleString("en-IN")}
        </text>
        <polyline
          fill="none"
          stroke="#16A37B"
          strokeWidth="2.5"
          strokeLinecap="round"
          strokeLinejoin="round"
          points={expPts}
        />
        {hasTheo && (
          <polyline
            fill="none"
            stroke="#315FEA"
            strokeWidth="2"
            strokeDasharray="5 3"
            points={theoPts}
          />
        )}
        <text x={padL} y={h - 6} fill="#78869A" fontSize="10.5">
          {minX}
        </text>
        <text x={w - 52} y={h - 6} fill="#78869A" fontSize="10.5">
          {maxX}
        </text>
      </svg>
    </div>
  );
}
