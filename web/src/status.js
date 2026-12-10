// Mirrors the statuses `classify` in bloom_watch.py can return. The browser
// never decides a status; it only paints one.
export const STATUS = {
  normal: {
    label: "Normal",
    cls: "st-normal",
    color: "#1a7f4b",
    desc: "No unusual signal was detected by the screening system in the available observation.",
  },
  review: {
    label: "Needs Review",
    cls: "st-review",
    color: "#b26a00",
    desc: "An unusual signal was detected, but further investigation may be needed.",
  },
  high: {
    label: "High Concern",
    cls: "st-high",
    color: "#b3261e",
    desc: "A strong, sufficiently reliable unusual signal was detected and should receive priority review.",
  },
  insufficient: {
    label: "Insufficient Data",
    cls: "st-insufficient",
    color: "#5f6368",
    desc: "There is not enough suitable data to make a reliable assessment.",
  },
};

export const STATUS_ORDER = ["high", "review", "insufficient", "normal"];

export const label = (s) => (STATUS[s] || STATUS.insufficient).label;
export const color = (s) => (STATUS[s] || STATUS.insufficient).color;
export const NEEDS_ATTENTION = new Set(["review", "high"]);

export function formatDate(iso) {
  if (!iso) return "no date";
  const d = new Date(`${iso}T00:00:00Z`);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  });
}

/** Whole days between an ISO date and today (UTC), or null. */
export function daysAgo(iso) {
  if (!iso) return null;
  const then = Date.parse(`${iso}T00:00:00Z`);
  if (Number.isNaN(then)) return null;
  const now = new Date();
  const today = Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate());
  return Math.round((today - then) / 86400000);
}

/** "1 Dec 2026 (4 days ago)" — never lets a stale date read as today. */
export function dateWithAge(iso) {
  const age = daysAgo(iso);
  if (age === null) return formatDate(iso);
  if (age < 0) return `${formatDate(iso)} (dated in the future)`;
  if (age === 0) return `${formatDate(iso)} (today)`;
  if (age === 1) return `${formatDate(iso)} (yesterday)`;
  return `${formatDate(iso)} (${age} days ago)`;
}

/** A generated-at timestamp as HH:MM UTC. */
export function formatTime(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return `${d.toISOString().slice(11, 16)} UTC`;
}
