export type Group<T> = { title: string; rows: T[] };

const midnight = (at: Date) => new Date(at.getFullYear(), at.getMonth(), at.getDate()).getTime();

/** Chats under Today, Yesterday, This week, then months. `updated` is in seconds. */
export function byDay<T extends { updated: number }>(rows: T[], now = new Date()): Group<T>[] {
  const today = midnight(now), day = 86_400_000, out: Group<T>[] = [];
  for (const row of [...rows].sort((a, b) => b.updated - a.updated)) {
    const at = new Date(row.updated * 1000), days = Math.round((today - midnight(at)) / day);
    const title = days <= 0 ? 'Today' : days === 1 ? 'Yesterday' : days < 7 ? 'This week'
      : at.toLocaleDateString(undefined, at.getFullYear() === now.getFullYear() ? { month: 'long' } : { month: 'long', year: 'numeric' });
    if (out[out.length - 1]?.title === title) out[out.length - 1].rows.push(row); else out.push({ title, rows: [row] });
  }
  return out;
}

/** A reminder's time as the AI gave it, if it is a real one still to come. */
export function reminderAt(text: unknown, now = Date.now()): Date | null {
  const at = typeof text === 'string' ? new Date(text) : null;
  return at && Number.isFinite(at.getTime()) && at.getTime() > now + 1000 && at.getTime() < now + 5 * 365 * 86_400_000 ? at : null;
}
