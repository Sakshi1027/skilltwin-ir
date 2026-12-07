"use client";

import React from "react";

export interface ActivityDay {
  date: string; // YYYY-MM-DD
  count: number;
}

interface WeeklyActivityHeatmapProps {
  activityDates: string[]; // ISO timestamps from real practice/assessments
}

export function WeeklyActivityHeatmap({
  activityDates,
}: WeeklyActivityHeatmapProps) {
  // Build 12 weeks (84 days) ending today
  const countsByDay = new Map<string, number>();
  for (const iso of activityDates) {
    const key = iso.slice(0, 10);
    countsByDay.set(key, (countsByDay.get(key) ?? 0) + 1);
  }

  const today = new Date();
  const days: ActivityDay[] = [];
  for (let i = 83; i >= 0; i--) {
    const d = new Date(today);
    d.setDate(today.getDate() - i);
    const key = d.toISOString().slice(0, 10);
    days.push({ date: key, count: countsByDay.get(key) ?? 0 });
  }

  const weeks: ActivityDay[][] = [];
  for (let w = 0; w < 12; w++) {
    weeks.push(days.slice(w * 7, w * 7 + 7));
  }

  const totalSessions = activityDates.length;

  const cellColor = (count: number) => {
    if (count === 0) return "bg-slate-100 dark:bg-slate-800/80";
    if (count === 1) return "bg-indigo-200 dark:bg-indigo-900/70";
    if (count === 2) return "bg-indigo-400 dark:bg-indigo-600";
    return "bg-indigo-600 dark:bg-indigo-400";
  };

  return (
    <div className="rounded-2xl border border-slate-200/80 dark:border-slate-800 bg-white dark:bg-[#111520] p-6 shadow-sm">
      <div className="flex items-center justify-between gap-2 mb-4">
        <div>
          <h2 className="text-base font-bold text-slate-900 dark:text-white">
            Weekly Practice Activity
          </h2>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
            {totalSessions > 0
              ? `${totalSessions} recorded practice & assessment session${totalSessions === 1 ? "" : "s"} over the last 12 weeks`
              : "No practice sessions recorded yet — complete a session to light up your heatmap"}
          </p>
        </div>
        <div className="flex items-center gap-1.5 text-[11px] text-slate-400">
          <span>Less</span>
          <span className="w-2.5 h-2.5 rounded-xs bg-slate-100 dark:bg-slate-800" />
          <span className="w-2.5 h-2.5 rounded-xs bg-indigo-200 dark:bg-indigo-900/70" />
          <span className="w-2.5 h-2.5 rounded-xs bg-indigo-400 dark:bg-indigo-600" />
          <span className="w-2.5 h-2.5 rounded-xs bg-indigo-600 dark:bg-indigo-400" />
          <span>More</span>
        </div>
      </div>

      <div className="overflow-x-auto">
        <div className="inline-flex gap-1.5 min-w-full justify-between">
          {weeks.map((week, wi) => (
            <div key={wi} className="flex flex-col gap-1.5">
              {week.map((day) => (
                <div
                  key={day.date}
                  title={`${day.date}: ${day.count} session${day.count === 1 ? "" : "s"}`}
                  className={`w-3.5 h-3.5 sm:w-4 sm:h-4 rounded-sm transition-colors ${cellColor(
                    day.count
                  )}`}
                />
              ))}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
