import { EquityPoint } from "@/lib/types";

export function EquityCurveChart({ points }: { points: EquityPoint[] }) {
  if (!points || points.length === 0) {
    return (
      <div className="flex h-64 items-center justify-center rounded-xl border border-dashed border-tk-border bg-tk-surface px-4 text-center text-xs text-tk-muted">
        Upload a tradebook CSV/XLSX or load the demo dataset to render your Gross vs. True Net equity curve.
      </div>
    );
  }

  const width = 640;
  const height = 250;
  const padL = 62;
  const padR = 18;
  const padT = 18;
  const padB = 30;

  const allY = [0, ...points.flatMap((p) => [p.cumulative_gross, p.cumulative_net])];
  const minY = Math.min(...allY);
  const maxY = Math.max(...allY);
  const spanY = Math.max(100, maxY - minY);

  const xPos = (i: number) =>
    points.length === 1
      ? padL + (width - padL - padR) / 2
      : padL + (i / (points.length - 1)) * (width - padL - padR);

  const yPos = (val: number) =>
    padT + ((maxY - val) / spanY) * (height - padT - padB);

  const grossPath = points
    .map((p, i) => `${xPos(i).toFixed(1)},${yPos(p.cumulative_gross).toFixed(1)}`)
    .join(" ");
  const netPath = points
    .map((p, i) => `${xPos(i).toFixed(1)},${yPos(p.cumulative_net).toFixed(1)}`)
    .join(" ");

  const zeroY = yPos(0);
  const firstX = xPos(0).toFixed(1);
  const lastX = xPos(points.length - 1).toFixed(1);
  const areaPoints = `${firstX},${zeroY.toFixed(1)} ${netPath} ${lastX},${zeroY.toFixed(1)}`;

  return (
    <svg viewBox={`0 0 ${width} ${height}`} className="h-64 w-full">
      <defs>
        <linearGradient id="tkNetFill" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#16A37B" stopOpacity="0.14" />
          <stop offset="100%" stopColor="#16A37B" stopOpacity="0.01" />
        </linearGradient>
      </defs>

      {[0.25, 0.5, 0.75].map((frac) => {
        const y = padT + frac * (height - padT - padB);
        return (
          <line
            key={frac}
            x1={padL}
            y1={y}
            x2={width - padR}
            y2={y}
            stroke="#E8EDF3"
            strokeWidth="1"
          />
        );
      })}

      <line
        x1={padL}
        y1={zeroY}
        x2={width - padR}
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
      <text x={4} y={height - padB} fill="#78869A" fontSize="10.5">
        ₹{minY.toLocaleString("en-IN")}
      </text>

      {points.length > 1 && <polygon fill="url(#tkNetFill)" points={areaPoints} />}
      <polyline
        fill="none"
        stroke="#315FEA"
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
        points={grossPath}
      />
      <polyline
        fill="none"
        stroke="#16A37B"
        strokeWidth="2.5"
        strokeLinecap="round"
        strokeLinejoin="round"
        points={netPath}
      />
      <text x={padL} y={height - 6} fill="#78869A" fontSize="10.5">
        Trade 1
      </text>
      <text x={width - 70} y={height - 6} fill="#78869A" fontSize="10.5">
        Trade {points.length}
      </text>
    </svg>
  );
}
