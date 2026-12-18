"use client";

import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

export const SERIES_COLORS = {
  cpu: "#38bdf8",
  memory: "#a78bfa",
  disk: "#f59e0b",
  sent: "#34d399",
  received: "#22d3ee",
  net: "#34d399",
};

export type ChartPoint = Record<string, string | number | null>;

export interface SeriesConfig {
  key: string;
  label: string;
  color: string;
}

export function TrendChart({
  data,
  series,
  height = 240,
  unit = "%",
  domain,
  emptyMessage = "No samples in this window yet.",
}: {
  data: ChartPoint[];
  series: SeriesConfig[];
  height?: number;
  unit?: string;
  domain?: [number, number];
  emptyMessage?: string;
}) {
  if (!data.length) {
    return (
      <div
        className="flex items-center justify-center rounded-lg border border-dashed border-border bg-raised/40 px-4 text-center text-xs text-muted"
        style={{ height }}
      >
        {emptyMessage}
      </div>
    );
  }

  return (
    <div>
      <div className="mb-2 flex flex-wrap items-center gap-4">
        {series.map((item) => (
          <span key={item.key} className="inline-flex items-center gap-1.5 text-[11px] text-muted">
            <span
              className="h-2 w-2 rounded-full"
              style={{ backgroundColor: item.color }}
            />
            {item.label}
          </span>
        ))}
      </div>
      <div style={{ height }}>
        <ResponsiveContainer width="100%" height="100%">
          <AreaChart data={data} margin={{ top: 4, right: 8, bottom: 0, left: -14 }}>
            <defs>
              {series.map((item) => (
                <linearGradient key={item.key} id={`grad-${item.key}`} x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor={item.color} stopOpacity={0.28} />
                  <stop offset="100%" stopColor={item.color} stopOpacity={0.02} />
                </linearGradient>
              ))}
            </defs>
            <CartesianGrid stroke="var(--border)" strokeDasharray="3 4" vertical={false} />
            <XAxis
              dataKey="time"
              tick={{ fontSize: 10, fill: "var(--muted)" }}
              axisLine={{ stroke: "var(--border)" }}
              tickLine={false}
              minTickGap={44}
              interval="preserveStartEnd"
            />
            <YAxis
              domain={domain}
              tick={{ fontSize: 10, fill: "var(--muted)" }}
              axisLine={false}
              tickLine={false}
              width={52}
              tickFormatter={(value: number) => `${Math.round(value)}${unit === "%" ? "%" : ""}`}
            />
            <Tooltip
              contentStyle={{
                background: "var(--surface)",
                border: "1px solid var(--border)",
                borderRadius: 8,
                fontSize: 12,
                color: "var(--fg)",
                boxShadow: "0 8px 24px rgba(0,0,0,0.15)",
              }}
              labelStyle={{ color: "var(--muted)", fontSize: 11 }}
              itemStyle={{ color: "var(--fg)" }}
              formatter={(value, name) => [
                `${Number(value).toFixed(1)}${unit}`,
                String(name),
              ]}
            />
            {series.map((item) => (
              <Area
                key={item.key}
                type="monotone"
                dataKey={item.key}
                name={item.label}
                stroke={item.color}
                strokeWidth={1.8}
                fill={`url(#grad-${item.key})`}
                dot={false}
                activeDot={{ r: 3, strokeWidth: 0 }}
                isAnimationActive={false}
                connectNulls={false}
              />
            ))}
          </AreaChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}

export function Sparkline({
  data,
  dataKey,
  color,
  height = 44,
}: {
  data: ChartPoint[];
  dataKey: string;
  color: string;
  height?: number;
}) {
  if (data.length < 2) {
    return <div style={{ height }} aria-hidden="true" />;
  }
  return (
    <div style={{ height }} aria-hidden="true">
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={data} margin={{ top: 2, right: 0, bottom: 0, left: 0 }}>
          <defs>
            <linearGradient id={`spark-${dataKey}`} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={color} stopOpacity={0.35} />
              <stop offset="100%" stopColor={color} stopOpacity={0} />
            </linearGradient>
          </defs>
          <Area
            type="monotone"
            dataKey={dataKey}
            stroke={color}
            strokeWidth={1.5}
            fill={`url(#spark-${dataKey})`}
            dot={false}
            isAnimationActive={false}
          />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}
