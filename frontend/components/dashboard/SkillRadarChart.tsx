"use client";

import React from "react";
import Link from "next/link";

export interface RadarAxis {
  label: string;
  studentPct: number; // 0-100
  targetPct: number; // 0-100 (e.g. 75)
}

interface SkillRadarChartProps {
  axes: RadarAxis[];
  gaps: { name: string; currentPct: number; targetPct: number }[];
  roleName: string;
}

export function SkillRadarChart({
  axes,
  gaps,
  roleName,
}: SkillRadarChartProps) {
  const size = 240;
  const cx = size / 2;
  const cy = size / 2;
  const maxR = 82;

  const displayAxes =
    axes.length >= 3
      ? axes.slice(0, 6)
      : [
          { label: "DSA", studentPct: 35, targetPct: 75 },
          { label: "Languages", studentPct: 50, targetPct: 75 },
          { label: "Web/Backend", studentPct: 40, targetPct: 75 },
          { label: "Databases", studentPct: 30, targetPct: 75 },
          { label: "CS Core", studentPct: 25, targetPct: 75 },
        ];

  const count = displayAxes.length;

  const pointAt = (index: number, pct: number) => {
    const angle = (Math.PI * 2 * index) / count - Math.PI / 2;
    const r = (Math.max(5, Math.min(100, pct)) / 100) * maxR;
    return [cx + r * Math.cos(angle), cy + r * Math.sin(angle)] as const;
  };

  const toPolygon = (values: number[]) =>
    values
      .map((v, i) => {
        const [x, y] = pointAt(i, v);
        return `${x.toFixed(1)},${y.toFixed(1)}`;
      })
      .join(" ");

  const targetPoly = toPolygon(displayAxes.map((a) => a.targetPct));
  const studentPoly = toPolygon(displayAxes.map((a) => a.studentPct));

  return (
    <div className="rounded-2xl border border-slate-200/80 dark:border-slate-800 bg-white dark:bg-[#111520] p-6 shadow-sm">
      <div className="flex items-center justify-between gap-2 mb-4 flex-wrap">
        <div>
          <h2 className="text-base font-bold text-slate-900 dark:text-white">
            Skill Strengths vs. {roleName}
          </h2>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
            Indigo = your current mastery · Dashed = role benchmark
          </p>
        </div>
        <Link
          href="/readiness"
          className="text-xs font-semibold text-indigo-600 dark:text-indigo-400 hover:underline"
        >
          Full breakdown →
        </Link>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-6 items-center">
        {/* SVG Radar */}
        <div className="flex justify-center">
          <svg
            viewBox={`0 0 ${size} ${size}`}
            className="w-56 h-56 overflow-visible"
            role="img"
            aria-label={`Skill radar chart comparing strengths against ${roleName}`}
          >
            {[25, 50, 75, 100].map((ring) => (
              <polygon
                key={ring}
                points={toPolygon(displayAxes.map(() => ring))}
                fill="none"
                stroke="currentColor"
                className="text-slate-200 dark:text-slate-800"
                strokeWidth="1"
              />
            ))}
            {displayAxes.map((_, i) => {
              const [x, y] = pointAt(i, 100);
              return (
                <line
                  key={i}
                  x1={cx}
                  y1={cy}
                  x2={x}
                  y2={y}
                  stroke="currentColor"
                  className="text-slate-200 dark:text-slate-800"
                  strokeWidth="1"
                />
              );
            })}
            <polygon
              points={targetPoly}
              fill="rgba(148, 163, 184, 0.12)"
              stroke="#94a3b8"
              strokeWidth="1.5"
              strokeDasharray="4 3"
            />
            <polygon
              points={studentPoly}
              fill="rgba(99, 102, 241, 0.22)"
              stroke="#6366f1"
              strokeWidth="2"
            />
            {displayAxes.map((axis, i) => {
              const [lx, ly] = pointAt(i, 118);
              return (
                <text
                  key={axis.label}
                  x={lx}
                  y={ly}
                  textAnchor="middle"
                  dominantBaseline="middle"
                  className="fill-slate-600 dark:fill-slate-400 text-[10px] font-semibold"
                >
                  {axis.label}
                </text>
              );
            })}
          </svg>
        </div>

        {/* Skill Gaps beside radar */}
        <div className="space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
              Priority Skill Gaps
            </h3>
            <Link
              href="/root-cause"
              className="text-xs font-medium text-rose-600 dark:text-rose-400 hover:underline"
            >
              Run RCA
            </Link>
          </div>
          {gaps.length === 0 ? (
            <div className="rounded-xl border border-emerald-200 dark:border-emerald-800/60 bg-emerald-50/70 dark:bg-emerald-950/30 p-3.5 text-xs text-emerald-700 dark:text-emerald-300">
              No major skill gaps detected yet. Complete a diagnostic or readiness check for deeper insights.
            </div>
          ) : (
            <div className="space-y-2.5">
              {gaps.slice(0, 4).map((g) => (
                <div
                  key={g.name}
                  className="rounded-xl border border-slate-200/80 dark:border-slate-800 bg-slate-50/80 dark:bg-[#161b28] p-3"
                >
                  <div className="flex items-center justify-between text-xs mb-1.5">
                    <span className="font-semibold text-slate-900 dark:text-slate-100">
                      {g.name}
                    </span>
                    <span className="font-semibold text-rose-600 dark:text-rose-400 tabular-nums">
                      {g.currentPct}% / {g.targetPct}%
                    </span>
                  </div>
                  <div className="h-1.5 w-full rounded-full bg-slate-200 dark:bg-slate-800 overflow-hidden">
                    <div
                      className="h-full rounded-full bg-rose-500"
                      style={{ width: `${Math.max(6, g.currentPct)}%` }}
                    />
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
