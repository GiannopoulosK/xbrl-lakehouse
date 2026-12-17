export const MAX_SERIES = 6;

/**
 * A colour slot per company that stays with it: removing one company does not
 * repaint the others, and a new one takes the first free slot.
 */
export function assignSlots(
  ids: readonly string[],
  previous: ReadonlyMap<string, number>,
): Map<string, number> {
  const slots = new Map<string, number>();
  for (const id of ids) {
    const slot = previous.get(id);
    if (slot !== undefined) slots.set(id, slot);
  }
  const taken = new Set(slots.values());
  for (const id of ids) {
    if (slots.has(id)) continue;
    let slot = 1;
    while (taken.has(slot)) slot += 1;
    taken.add(slot);
    slots.set(id, slot);
  }
  return slots;
}
