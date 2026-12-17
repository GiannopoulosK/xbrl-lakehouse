import { Link } from "react-router";
import type { NullReason } from "../api/client";
import { change, compact, exact, nullReason } from "../lib/format";

/** A figure that opens its source, or the reason there is none. */
export function Value({
  fact,
}: {
  fact:
    | {
        fact_id: string;
        value: number | null;
        currency: string | null;
        null_reason: NullReason | null;
        is_revised?: boolean;
        original_value?: number | null;
      }
    | undefined;
}) {
  if (!fact) return <span className="muted">–</span>;
  const { value, currency } = fact;
  if (value === null) {
    const reason = nullReason(fact.null_reason);
    return (
      <Link
        className="value value-null"
        to={`/facts/${fact.fact_id}`}
        title={reason.long}
      >
        {reason.short}
      </Link>
    );
  }
  const original = fact.original_value;
  const revised =
    fact.is_revised && original !== null && original !== undefined
      ? `Revised ${change(original, value) ?? ""} from ${exact(original)}`
      : fact.is_revised
        ? "Revised"
        : undefined;
  return (
    <Link
      className="value"
      to={`/facts/${fact.fact_id}`}
      title={`${exact(value)} ${currency ?? ""}${revised ? `. ${revised}` : ""}`}
    >
      {compact(value)}
      {revised && (
        <sup className="revised" aria-label={revised}>
          R
        </sup>
      )}
    </Link>
  );
}
