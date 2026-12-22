"use client";

import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { dateLabel, latency, type DailyMetrics } from "./metrics";
import styles from "./analytics.module.css";

const axis = { fontSize: 12, fill: "#5d5367" };
const padding = { left: 0, right: 14, top: 10 };

export default function Charts({ daily }: { daily: DailyMetrics[] }) {
  const chart = daily.map((day) => ({ ...day, unverified_tasks: day.tasks - day.completed_tasks }));
  return (
    <div className={styles.charts}>
      <section className={styles.chart} aria-labelledby="volume-heading">
        <h2 id="volume-heading">Call volume</h2>
        <div className={styles.plot}>
          <ResponsiveContainer width="100%" height="100%" minWidth={0}>
            <BarChart data={chart} margin={padding}>
              <CartesianGrid stroke="#ede5ee" vertical={false} />
              <XAxis dataKey="day" tickFormatter={dateLabel} tick={axis} minTickGap={22} />
              <YAxis allowDecimals={false} width={32} tick={axis} />
              <Tooltip labelFormatter={(value) => dateLabel(String(value))} />
              <Legend />
              <Bar dataKey="ended" stackId="calls" name="Ended" fill="#6650a3" isAnimationActive={false} />
              <Bar dataKey="failed" stackId="calls" name="Failed" fill="#b34b46" isAnimationActive={false} />
              <Bar dataKey="interrupted" stackId="calls" name="Interrupted" fill="#a57924" isAnimationActive={false} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </section>
      <section className={styles.chart} aria-labelledby="latency-heading">
        <h2 id="latency-heading">Reply latency</h2>
        {daily.some((day) => day.replies) ? <div className={styles.plot}>
          <ResponsiveContainer width="100%" height="100%" minWidth={0}>
            <LineChart data={chart} margin={padding}>
              <CartesianGrid stroke="#ede5ee" vertical={false} />
              <XAxis dataKey="day" tickFormatter={dateLabel} tick={axis} minTickGap={22} />
              <YAxis width={58} tick={axis} domain={[0, "auto"]} tickFormatter={(ms) => latency(ms)} />
              <Tooltip labelFormatter={(value) => dateLabel(String(value))} formatter={(value) => latency(Number(value))} />
              <Legend />
              <Line dataKey="median_ms" name="Median" stroke="#6650a3" strokeWidth={2} dot={{ r: 3 }} isAnimationActive={false} />
              <Line dataKey="p95_ms" name="P95" stroke="#287969" strokeWidth={2} strokeDasharray="5 3" dot={{ r: 3 }} isAnimationActive={false} />
            </LineChart>
          </ResponsiveContainer>
        </div> : <p className={styles.chartEmpty}>No measured replies in this period.</p>}
      </section>
      <section className={styles.chart} aria-labelledby="tasks-heading">
        <h2 id="tasks-heading">Appointment tasks</h2>
        {daily.some((day) => day.tasks) ? <div className={styles.plot}>
          <ResponsiveContainer width="100%" height="100%" minWidth={0}>
            <BarChart data={chart} margin={padding}>
              <CartesianGrid stroke="#ede5ee" vertical={false} />
              <XAxis dataKey="day" tickFormatter={dateLabel} tick={axis} minTickGap={22} />
              <YAxis allowDecimals={false} width={32} tick={axis} />
              <Tooltip labelFormatter={(value) => dateLabel(String(value))} />
              <Legend />
              <Bar dataKey="completed_tasks" stackId="tasks" name="Completed" fill="#287969" isAnimationActive={false} />
              <Bar dataKey="unverified_tasks" stackId="tasks" name="Unverified" fill="#a57924" isAnimationActive={false} />
            </BarChart>
          </ResponsiveContainer>
        </div> : <p className={styles.chartEmpty}>No confirmed appointment actions in this period.</p>}
      </section>
    </div>
  );
}
