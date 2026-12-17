import type { ReactNode } from "react";
import type { UseQueryResult } from "@tanstack/react-query";
import { useLasting } from "../lib/hooks";

function Loading() {
  const slow = useLasting(true, 2500);
  return (
    <div className="status" role="status">
      <span className="spinner" aria-hidden="true" />
      <span>
        {slow ? "Starting the data warehouse. This can take a few seconds." : "Loading"}
      </span>
    </div>
  );
}

/** The result of a query once there is one; until then, what is happening. */
export function Loaded<T>({
  query,
  children,
}: {
  query: UseQueryResult<T>;
  children: (data: T) => ReactNode;
}) {
  if (query.data !== undefined)
    return (
      <div className={query.isPlaceholderData ? "stale" : undefined}>
        {children(query.data)}
      </div>
    );
  if (query.isError)
    return (
      <div className="status status-error" role="alert">
        <span>{query.error.message}</span>
        <button type="button" onClick={() => void query.refetch()}>
          Try again
        </button>
      </div>
    );
  return <Loading />;
}
