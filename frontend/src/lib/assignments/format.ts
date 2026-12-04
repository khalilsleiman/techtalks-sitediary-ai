// Date helpers. Due dates arrive as "YYYY-MM-DD"; timestamps as ISO strings.

/** Today's date in the user's local time zone, as YYYY-MM-DD. */
export function todayIso(): string {
  const now = new Date();
  const y = now.getFullYear();
  const m = String(now.getMonth() + 1).padStart(2, "0");
  const d = String(now.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

/** "2026-12-07" -> "7 Dec 2026" without time-zone shifts. */
export function formatDate(isoDate: string): string {
  const [y, m, d] = isoDate.split("-").map(Number);
  const date = new Date(y, m - 1, d);
  return date.toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
}

export function formatDateTime(isoTimestamp: string): string {
  return new Date(isoTimestamp).toLocaleString(undefined, {
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

/** True when an unfinished defect is past its due date. */
export function isOverdue(dueDate: string, needsAction: boolean): boolean {
  return needsAction && dueDate < todayIso();
}
