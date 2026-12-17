import { useState } from "react";
import { useNavigate } from "react-router";
import type { FinancialValue } from "../api/client";
import { compact, exact, nullReason, tick } from "../lib/format";
import { useWidth } from "../lib/hooks";
import { linear, niceTicks } from "../lib/scale";

const HEIGHT = 168;
const LABEL_WIDTH = 46;
const MARGIN = { top: 18, right: 14, bottom: 22, left: 46 };

/** A column from the zero line, rounded at its end only. */
function column(x: number, width: number, zero: number, end: number): string {
  const r = Math.min(4, width / 2, Math.abs(end - zero));
  const s = end < zero ? 1 : -1;
  return `M${x},${zero}V${end + s * r}Q${x},${end} ${x + r},${end}H${x + width - r}Q${x + width},${end} ${x + width},${end + s * r}V${zero}Z`;
}

/** One metric by fiscal year. The table below the charts has every value too. */
export function BarChart({
  label,
  years,
  values,
}: {
  label: string;
  years: readonly number[];
  values: ReadonlyMap<number, FinancialValue>;
}) {
  const [ref, width] = useWidth<HTMLDivElement>(340);
  const [active, setActive] = useState<number | null>(null);
  const navigate = useNavigate();

  const ticks = niceTicks([...values.values()].flatMap((v) => v.value ?? []));
  const y = linear(
    [ticks[0] ?? 0, ticks.at(-1) ?? 1],
    [HEIGHT - MARGIN.bottom, MARGIN.top],
  );
  const band = (width - MARGIN.left - MARGIN.right) / Math.max(years.length, 1);
  const bar = Math.min(24, Math.max(3, band - Math.max(2, band * 0.35)));
  const every = Math.ceil(34 / band);
  const last = years.findLast((year) => values.get(year)?.value != null);
  // The last value's label clears the bars beside it, which it can reach over.
  const labelX = MARGIN.left + (years.indexOf(last ?? 0) + 0.5) * band;
  const reached = years.flatMap((year, i) => {
    const value = values.get(year)?.value;
    const x = MARGIN.left + (i + 0.5) * band;
    const near = Math.abs(x - labelX) < LABEL_WIDTH / 2 + bar / 2;
    return near && value != null ? [y(value)] : [];
  });
  const shown = active === null ? undefined : values.get(active);

  return (
    <div className="chart" ref={ref}>
      <svg
        width={width}
        height={HEIGHT}
        role="img"
        aria-label={`${label} by fiscal year`}
        onPointerLeave={() => setActive(null)}
      >
        {ticks.map((t) => (
          <g key={t}>
            <line
              className={t === 0 ? "baseline" : "grid"}
              x1={MARGIN.left}
              x2={width - MARGIN.right}
              y1={y(t)}
              y2={y(t)}
            />
            <text
              className="tick"
              x={MARGIN.left - 6}
              y={y(t)}
              dy="0.32em"
              textAnchor="end"
            >
              {tick(t)}
            </text>
          </g>
        ))}
        {years.map((year, i) => {
          const fact = values.get(year);
          const value = fact?.value ?? null;
          const left = MARGIN.left + i * band;
          const middle = left + band / 2;
          return (
            <g key={year}>
              {value !== null && (
                <path
                  className={active === year ? "bar bar-active" : "bar"}
                  d={column(middle - bar / 2, bar, y(0), y(value))}
                />
              )}
              {fact && value === null && (
                <text className="tick" x={middle} y={y(0) - 6} textAnchor="middle">
                  n/a
                </text>
              )}
              {year === last && value !== null && active === null && (
                <text
                  className="bar-label"
                  x={Math.min(middle, width - LABEL_WIDTH / 2)}
                  y={value < 0 ? Math.max(...reached) + 13 : Math.min(...reached) - 5}
                  textAnchor="middle"
                >
                  {compact(value)}
                </text>
              )}
              {(years.length - 1 - i) % every === 0 && (
                <text className="tick" x={middle} y={HEIGHT - 6} textAnchor="middle">
                  {year}
                </text>
              )}
              <rect
                className="hit"
                x={left}
                y={0}
                width={band}
                height={HEIGHT}
                onPointerEnter={() => setActive(year)}
                onClick={() => fact && void navigate(`/facts/${fact.fact_id}`)}
              />
            </g>
          );
        })}
      </svg>
      {active !== null && (
        <div
          className="tooltip"
          style={{
            left: Math.min(
              Math.max(MARGIN.left + (years.indexOf(active) + 0.5) * band, 80),
              width - 80,
            ),
          }}
        >
          <strong>
            {shown?.value != null
              ? `${exact(shown.value)} ${shown.currency ?? ""}`
              : shown
                ? nullReason(shown.null_reason).short
                : "No filing"}
          </strong>
          <span>
            FY{active}
            {shown?.is_revised && " · revised"}
          </span>
        </div>
      )}
    </div>
  );
}
