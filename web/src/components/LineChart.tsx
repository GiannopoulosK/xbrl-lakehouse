import { useState, type PointerEvent } from "react";
import { compact, tick } from "../lib/format";
import { useWidth } from "../lib/hooks";
import { linear, niceTicks } from "../lib/scale";

export interface Series {
  id: string;
  name: string;
  /** The line's short name at its end. */
  short: string;
  /** Colour slot, 1 to 6. */
  slot: number;
  values: ReadonlyMap<number, number | null>;
}

const HEIGHT = 340;
const MARGIN = { top: 14, right: 78, bottom: 26, left: 52 };
const LABEL_GAP = 15;

/** Companies over fiscal years. A missing year breaks the line. The page shows the
 * legend: the chosen companies, each with its colour. */
export function LineChart({
  label,
  years,
  series,
  unit,
}: {
  label: string;
  years: readonly number[];
  series: readonly Series[];
  unit: string;
}) {
  const [ref, width] = useWidth<HTMLDivElement>(800);
  const [active, setActive] = useState<number | null>(null);

  const all = series.flatMap((s) => [...s.values.values()].flatMap((v) => v ?? []));
  const ticks = niceTicks(all, 5);
  const y = linear(
    [ticks[0] ?? 0, ticks.at(-1) ?? 1],
    [HEIGHT - MARGIN.bottom, MARGIN.top],
  );
  const step = (width - MARGIN.left - MARGIN.right) / Math.max(years.length - 1, 1);
  const x = (year: number) => MARGIN.left + years.indexOf(year) * step;
  const every = Math.ceil(44 / step);

  const points = (s: Series) =>
    years.flatMap((year) => {
      const value = s.values.get(year);
      return value === null || value === undefined ? [] : [{ year, value }];
    });
  const path = (s: Series) =>
    points(s)
      .map(({ year, value }) => {
        const joined = s.values.get(year - 1) != null && year !== years[0];
        return `${joined ? "L" : "M"}${x(year)},${y(value)}`;
      })
      .join("");

  // Names at the line ends, only where they do not run into each other.
  const ends = series
    .flatMap((s) => {
      const end = points(s).at(-1);
      return end ? [{ series: s, ...end }] : [];
    })
    .sort((a, b) => y(a.value) - y(b.value));
  const labelled = ends.filter((end, i) =>
    [ends[i - 1], ends[i + 1]].every(
      (other) => !other || Math.abs(y(other.value) - y(end.value)) >= LABEL_GAP,
    ),
  );

  const move = (event: PointerEvent<SVGSVGElement>) => {
    const left = event.clientX - event.currentTarget.getBoundingClientRect().left;
    const index = Math.round((left - MARGIN.left) / step);
    setActive(years[Math.min(Math.max(index, 0), years.length - 1)] ?? null);
  };

  return (
    <div className="chart" ref={ref}>
      <svg
        width={width}
        height={HEIGHT}
        role="img"
        aria-label={label}
        onPointerMove={move}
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
              x={MARGIN.left - 8}
              y={y(t)}
              dy="0.32em"
              textAnchor="end"
            >
              {tick(t)}
            </text>
          </g>
        ))}
        {years.map(
          (year, i) =>
            (years.length - 1 - i) % every === 0 && (
              <text
                key={year}
                className="tick"
                x={x(year)}
                y={HEIGHT - 6}
                textAnchor="middle"
              >
                {year}
              </text>
            ),
        )}
        {active !== null && (
          <line
            className="crosshair"
            x1={x(active)}
            x2={x(active)}
            y1={MARGIN.top}
            y2={HEIGHT - MARGIN.bottom}
          />
        )}
        {series.map((s) => (
          <path key={s.id} className={`line slot-${s.slot}`} d={path(s)} />
        ))}
        {ends.map((end) => (
          <circle
            key={end.series.id}
            className={`dot slot-${end.series.slot}`}
            cx={x(end.year)}
            cy={y(end.value)}
            r={4}
          />
        ))}
        {labelled.map((end) => (
          <text
            key={end.series.id}
            className="line-label"
            x={x(end.year) + 10}
            y={y(end.value)}
            dy="0.32em"
          >
            {end.series.short}
          </text>
        ))}
        {active !== null &&
          series.map((s) => {
            const value = s.values.get(active);
            return value === null || value === undefined ? null : (
              <circle
                key={s.id}
                className={`dot slot-${s.slot}`}
                cx={x(active)}
                cy={y(value)}
                r={4}
              />
            );
          })}
      </svg>
      {active !== null && (
        <div
          className="tooltip tooltip-list"
          style={
            x(active) > width / 2
              ? { right: width - x(active) + 12 }
              : { left: x(active) + 12 }
          }
        >
          <span>
            FY{active}, {unit}
          </span>
          {[...series]
            .sort(
              (a, b) =>
                (b.values.get(active) ?? -Infinity) -
                (a.values.get(active) ?? -Infinity),
            )
            .map((s) => {
              const value = s.values.get(active);
              return (
                <div key={s.id}>
                  <span className={`key slot-${s.slot}`} aria-hidden="true" />
                  <strong>{value == null ? "No value" : compact(value)}</strong>
                  <span>{s.name}</span>
                </div>
              );
            })}
        </div>
      )}
    </div>
  );
}
