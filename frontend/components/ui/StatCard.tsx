"use client";

import React from "react";

interface StatCardProps {
  title: string;
  value: string | number;
  trend?: string;
  trendTone?: "emerald" | "amber" | "rose" | "indigo" | "neutral";
  subtitle?: string;
  icon?: React.ReactNode;
  rightSlot?: React.ReactNode;
}

const TONE_MAP = {
  emerald: "bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-950/50 dark:text-emerald-300 dark:border-emerald-800/60",
  amber: "bg-amber-50 text-amber-700 border-amber-200 dark:bg-amber-950/50 dark:text-amber-300 dark:border-amber-800/60",
  rose: "bg-rose-50 text-rose-700 border-rose-200 dark:bg-rose-950/50 dark:text-rose-300 dark:border-rose-800/60",
  indigo: "bg-indigo-50 text-indigo-700 border-indigo-200 dark:bg-indigo-950/50 dark:text-indigo-300 dark:border-indigo-800/60",
  neutral: "bg-slate-100 text-slate-600 border-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700",
};

export function StatCard({
  title,
  value,
  trend,
  trendTone = "neutral",
  subtitle,
  icon,
  rightSlot,
}: StatCardProps) {
  return (
    <div className="rounded-2xl border border-slate-200/80 dark:border-slate-800 bg-white dark:bg-[#111520] p-6 shadow-sm hover:shadow-md hover:-translate-y-0.5 transition-all duration-200 flex items-center justify-between gap-4">
      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
          {icon && <span className="text-indigo-500 dark:text-indigo-400">{icon}</span>}
          <span className="truncate">{title}</span>
        </div>
        <div className="mt-2 flex items-baseline gap-2.5 flex-wrap">
          <span className="text-2xl sm:text-3xl font-bold tracking-tight text-slate-900 dark:text-white">
            {value}
          </span>
          {trend && (
            <span
              className={`inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-semibold border ${TONE_MAP[trendTone]}`}
            >
              {trend}
            </span>
          )}
        </div>
        {subtitle && (
          <p className="mt-1.5 text-xs text-slate-500 dark:text-slate-400 truncate">
            {subtitle}
          </p>
        )}
      </div>
      {rightSlot && <div className="shrink-0">{rightSlot}</div>}
    </div>
  );
}
