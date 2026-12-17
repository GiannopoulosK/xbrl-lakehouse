import type { ValueVersion } from "../api/client";

export interface Revision {
  key: string;
  original: ValueVersion;
  /** The versions that changed the value, oldest first. */
  changes: ValueVersion[];
  latest: ValueVersion;
}

/** The values that changed after they were first reported, latest change first. */
export function revisions(versions: readonly ValueVersion[]): Revision[] {
  const groups = Map.groupBy(versions, (v) => `${v.metric}|${v.period_end}`);
  return [...groups]
    .flatMap(([key, group]) => {
      const reported = group.filter((v) => v.value !== null);
      const changes = reported.filter((v) => v.value_changed);
      const original = reported[0];
      const latest = changes.at(-1);
      return original && latest ? [{ key, original, changes, latest }] : [];
    })
    .sort((a, b) => b.latest.filed_date.localeCompare(a.latest.filed_date));
}
