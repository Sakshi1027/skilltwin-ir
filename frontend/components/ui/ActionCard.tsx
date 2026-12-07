"use client";

import React from "react";
import Link from "next/link";
import { ArrowRightIcon, ClockIcon } from "./Icons";

interface ActionCardProps {
  title: string;
  description: string;
  href: string;
  icon: React.ReactNode;
  estimatedTime?: string;
  ctaLabel?: string;
  accent?: "indigo" | "emerald" | "amber" | "rose";
  badge?: string;
}

const ACCENT_MAP = {
  indigo: {
    iconWrap: "bg-indigo-50 text-indigo-600 dark:bg-indigo-950/70 dark:text-indigo-400",
    hover: "hover:border-indigo-300 dark:hover:border-indigo-700",
    cta: "text-indigo-600 dark:text-indigo-400",
  },
  emerald: {
    iconWrap: "bg-emerald-50 text-emerald-600 dark:bg-emerald-950/70 dark:text-emerald-400",
    hover: "hover:border-emerald-300 dark:hover:border-emerald-700",
    cta: "text-emerald-600 dark:text-emerald-400",
  },
  amber: {
    iconWrap: "bg-amber-50 text-amber-600 dark:bg-amber-950/70 dark:text-amber-400",
    hover: "hover:border-amber-300 dark:hover:border-amber-700",
    cta: "text-amber-600 dark:text-amber-400",
  },
  rose: {
    iconWrap: "bg-rose-50 text-rose-600 dark:bg-rose-950/70 dark:text-rose-400",
    hover: "hover:border-rose-300 dark:hover:border-rose-700",
    cta: "text-rose-600 dark:text-rose-400",
  },
};

export function ActionCard({
  title,
  description,
  href,
  icon,
  estimatedTime,
  ctaLabel = "Start",
  accent = "indigo",
  badge,
}: ActionCardProps) {
  const styles = ACCENT_MAP[accent];

  return (
    <Link
      href={href}
      className={`group rounded-2xl border border-slate-200/80 dark:border-slate-800 bg-white dark:bg-[#111520] p-5 shadow-sm hover:shadow-md hover:-translate-y-0.5 transition-all duration-200 flex flex-col justify-between gap-4 focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 ${styles.hover}`}
    >
      <div className="flex items-start gap-3.5">
        <div
          className={`w-10 h-10 rounded-xl flex items-center justify-center shrink-0 ${styles.iconWrap}`}
        >
          {icon}
        </div>
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-2 flex-wrap">
            <h3 className="text-sm font-semibold text-slate-900 dark:text-white group-hover:text-indigo-600 dark:group-hover:text-indigo-400 transition-colors">
              {title}
            </h3>
            {badge && (
              <span className="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300">
                {badge}
              </span>
            )}
          </div>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400 leading-relaxed">
            {description}
          </p>
        </div>
      </div>

      <div className="flex items-center justify-between pt-3 border-t border-slate-100 dark:border-slate-800/80">
        {estimatedTime ? (
          <span className="inline-flex items-center gap-1.5 text-xs text-slate-500 dark:text-slate-400">
            <ClockIcon className="w-3.5 h-3.5" />
            {estimatedTime}
          </span>
        ) : (
          <span />
        )}
        <span
          className={`inline-flex items-center gap-1 text-xs font-semibold ${styles.cta}`}
        >
          {ctaLabel}
          <ArrowRightIcon className="w-3.5 h-3.5 transition-transform group-hover:translate-x-0.5" />
        </span>
      </div>
    </Link>
  );
}
