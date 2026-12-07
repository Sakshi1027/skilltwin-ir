"use client";

import React from "react";

export type ProficiencyLevel = "Strong" | "Intermediate" | "Beginner";

interface SkillChipProps {
  name: string;
  category?: string;
  proficiency: ProficiencyLevel;
  progress: number; // 0-100
  fromResume?: boolean;
  onClick?: () => void;
}

const LEVEL_STYLES: Record<
  ProficiencyLevel,
  { badge: string; bar: string; border: string }
> = {
  Strong: {
    badge: "bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-950/60 dark:text-emerald-300 dark:border-emerald-800/60",
    bar: "bg-emerald-500",
    border: "hover:border-emerald-300 dark:hover:border-emerald-700",
  },
  Intermediate: {
    badge: "bg-amber-50 text-amber-700 border-amber-200 dark:bg-amber-950/60 dark:text-amber-300 dark:border-amber-800/60",
    bar: "bg-amber-500",
    border: "hover:border-amber-300 dark:hover:border-amber-700",
  },
  Beginner: {
    badge: "bg-rose-50 text-rose-700 border-rose-200 dark:bg-rose-950/60 dark:text-rose-300 dark:border-rose-800/60",
    bar: "bg-rose-500",
    border: "hover:border-rose-300 dark:hover:border-rose-700",
  },
};

export function SkillChip({
  name,
  category,
  proficiency,
  progress,
  fromResume = false,
  onClick,
}: SkillChipProps) {
  const styles = LEVEL_STYLES[proficiency];
  const clamped = Math.max(8, Math.min(100, Math.round(progress)));

  return (
    <div
      onClick={onClick}
      role={onClick ? "button" : undefined}
      tabIndex={onClick ? 0 : undefined}
      onKeyDown={
        onClick
          ? (e) => {
              if (e.key === "Enter" || e.key === " ") {
                e.preventDefault();
                onClick();
              }
            }
          : undefined
      }
      className={`rounded-xl border border-slate-200/90 dark:border-slate-800 bg-slate-50/70 dark:bg-[#161b28] p-3.5 transition-all duration-200 ${styles.border} ${
        onClick ? "cursor-pointer hover:-translate-y-0.5 hover:shadow-sm focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500" : ""
      }`}
    >
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="text-sm font-semibold text-slate-900 dark:text-slate-100 truncate">
            {name}
          </p>
          {category && (
            <p className="text-[11px] text-slate-500 dark:text-slate-400 truncate mt-0.5">
              {category}
            </p>
          )}
        </div>
        <span
          className={`shrink-0 px-2 py-0.5 rounded-full text-[11px] font-semibold border ${styles.badge}`}
        >
          {proficiency}
        </span>
      </div>

      <div className="mt-3">
        <div className="h-1.5 w-full rounded-full bg-slate-200 dark:bg-slate-800 overflow-hidden">
          <div
            className={`h-full rounded-full transition-all duration-500 ${styles.bar}`}
            style={{ width: `${clamped}%` }}
          />
        </div>
        <div className="mt-1.5 flex items-center justify-between text-[11px]">
          <span className="text-slate-500 dark:text-slate-400 tabular-nums">
            {clamped}% mastery
          </span>
          {fromResume && (
            <span className="px-1.5 py-0.5 rounded bg-indigo-50 dark:bg-indigo-950/60 text-indigo-600 dark:text-indigo-300 font-medium text-[10px]">
              Resume
            </span>
          )}
        </div>
      </div>
    </div>
  );
}
