export type Metrics = {
  calls: number;
  ended: number;
  failed: number;
  interrupted: number;
  replies: number;
  average_ms: number | null;
  median_ms: number | null;
  p95_ms: number | null;
  tasks: number;
  completed_tasks: number;
};

export type DailyMetrics = Metrics & { day: string };

export function latency(milliseconds: number | null) {
  return milliseconds === null ? "—" : `${(milliseconds / 1000).toFixed(2)} s`;
}

export function rate(metrics: Metrics) {
  return metrics.tasks ? `${(100 * metrics.completed_tasks / metrics.tasks).toFixed(1)}%` : "—";
}

export function dateLabel(day: string) {
  return new Intl.DateTimeFormat("en", { month: "short", day: "numeric", timeZone: "UTC" })
    .format(new Date(`${day}T00:00:00Z`));
}
