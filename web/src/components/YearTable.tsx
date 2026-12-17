import { useLayoutEffect, useRef, type ReactNode } from "react";

/** A table with a column per year. Too wide to fit, it opens on the latest years,
 * and the first column stays in view. */
export function YearTable({
  years,
  caption,
  corner,
  className,
  children,
}: {
  years: readonly number[];
  caption: ReactNode;
  corner: string;
  className: string;
  children: ReactNode;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const columns = years.length;
  useLayoutEffect(() => {
    if (ref.current) ref.current.scrollLeft = ref.current.scrollWidth;
  }, [columns]);
  return (
    <div className="table-scroll" ref={ref}>
      <table className={`pinned ${className}`}>
        <caption>
          <span>{caption}</span>
        </caption>
        <thead>
          <tr>
            <th scope="col">{corner}</th>
            {years.map((year) => (
              <th scope="col" key={year}>
                {year}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>{children}</tbody>
      </table>
    </div>
  );
}
