"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { getDevUserId } from "../services/devSession";
import { useTheme } from "../components/theme/ThemeProvider";
import { ProgressRing } from "../components/ui/ProgressRing";
import {
  ArrowRightIcon,
  BrainCircuitIcon,
  Code2Icon,
  GitBranchIcon,
  MicIcon,
  MoonIcon,
  SearchCheckIcon,
  SparklesIcon,
  SunIcon,
  TargetIcon,
} from "../components/ui/Icons";

export default function LandingPage() {
  const { theme, toggleTheme } = useTheme();
  const [hasSession, setHasSession] = useState(false);

  useEffect(() => {
    setHasSession(Boolean(getDevUserId()));
  }, []);

  const features = [
    {
      icon: <BrainCircuitIcon className="w-5 h-5 text-indigo-600 dark:text-indigo-400" />,
      bg: "bg-indigo-50 dark:bg-indigo-950/60",
      title: "Bayesian Skill Twin",
      desc: "Models your true mastery and uncertainty per topic instead of a single flat score.",
    },
    {
      icon: <GitBranchIcon className="w-5 h-5 text-emerald-600 dark:text-emerald-400" />,
      bg: "bg-emerald-50 dark:bg-emerald-950/60",
      title: "Root Cause & Skill Graph",
      desc: "Traces weak advanced topics back to missing prerequisite foundations.",
    },
    {
      icon: <Code2Icon className="w-5 h-5 text-amber-600 dark:text-amber-400" />,
      bg: "bg-amber-50 dark:bg-amber-950/60",
      title: "Docker Coding Sandbox",
      desc: "Write, run, and submit real code against hidden test suites in isolated containers.",
    },
    {
      icon: <MicIcon className="w-5 h-5 text-rose-600 dark:text-rose-400" />,
      bg: "bg-rose-50 dark:bg-rose-950/60",
      title: "AI Mock Interviews",
      desc: "Timed technical Q&A rooms with rubric scoring, strengths, and next steps.",
    },
  ];

  return (
    <div className="min-h-screen bg-slate-50 dark:bg-[#090b10] text-slate-900 dark:text-slate-100 flex flex-col transition-colors duration-200">
      {/* Header */}
      <header className="sticky top-0 z-20 bg-white/85 dark:bg-[#0d1018]/85 backdrop-blur-md border-b border-slate-200/80 dark:border-slate-800/90">
        <div className="max-w-6xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between gap-4">
          <Link href="/" className="inline-flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-xl bg-gradient-to-br from-indigo-500 to-violet-600 flex items-center justify-center text-white shadow-sm shadow-indigo-500/30">
              <SparklesIcon className="w-4 h-4" />
            </div>
            <span className="font-bold text-base tracking-tight text-slate-900 dark:text-white">
              SkillTwin
            </span>
            <span className="text-[10px] font-semibold px-1.5 py-0.5 rounded-md bg-indigo-50 text-indigo-600 dark:bg-indigo-950/70 dark:text-indigo-300">
              AI
            </span>
          </Link>

          <div className="flex items-center gap-2.5 sm:gap-3">
            <button
              type="button"
              onClick={toggleTheme}
              className="p-2 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#141926] text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
              aria-label={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
            >
              {theme === "dark" ? (
                <SunIcon className="w-4 h-4 text-amber-400" />
              ) : (
                <MoonIcon className="w-4 h-4" />
              )}
            </button>

            {hasSession ? (
              <Link
                href="/dashboard"
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white text-sm font-semibold shadow-sm transition-colors"
              >
                <span>Dashboard</span>
                <ArrowRightIcon className="w-4 h-4" />
              </Link>
            ) : (
              <>
                <Link
                  href="/login"
                  className="px-3.5 py-2 rounded-xl text-sm font-semibold text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
                >
                  Log In
                </Link>
                <Link
                  href="/onboarding"
                  className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white text-sm font-semibold shadow-sm transition-colors"
                >
                  <span>Get Started</span>
                  <ArrowRightIcon className="w-4 h-4" />
                </Link>
              </>
            )}
          </div>
        </div>
      </header>

      {/* Hero */}
      <main className="flex-1">
        <section className="max-w-6xl mx-auto px-4 sm:px-6 pt-14 pb-16 sm:pt-20 sm:pb-24 grid grid-cols-1 lg:grid-cols-12 gap-12 items-center">
          <div className="lg:col-span-7 space-y-6 animate-fade-in">
            <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-indigo-50 dark:bg-indigo-950/60 border border-indigo-200/80 dark:border-indigo-800/60 text-indigo-700 dark:text-indigo-300 text-xs font-semibold">
              <SparklesIcon className="w-3.5 h-3.5" />
              <span>Built for CS students targeting top engineering roles</span>
            </div>

            <h1 className="text-4xl sm:text-5xl font-bold tracking-tight text-slate-900 dark:text-white leading-[1.1]">
              Know exactly what to practice{" "}
              <span className="bg-gradient-to-r from-indigo-600 to-violet-600 dark:from-indigo-400 dark:to-violet-400 bg-clip-text text-transparent">
                before your interview.
              </span>
            </h1>

            <p className="text-base sm:text-lg text-slate-600 dark:text-slate-400 leading-relaxed max-w-xl">
              SkillTwin turns your resume, timed drills, coding submissions, and
              mock interviews into a live Bayesian model of your interview
              readiness — showing why you struggle and what to fix next.
            </p>

            <div className="flex flex-wrap items-center gap-3.5 pt-2">
              <Link
                id="get-started-btn"
                href={hasSession ? "/dashboard" : "/onboarding"}
                className="inline-flex items-center gap-2 px-6 py-3.5 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white font-semibold text-sm shadow-md shadow-indigo-500/20 transition-all"
              >
                <span>{hasSession ? "Open Dashboard" : "Get Started Free"}</span>
                <ArrowRightIcon className="w-4 h-4" />
              </Link>
              <Link
                id="login-btn"
                href="/login"
                className="inline-flex items-center gap-2 px-6 py-3.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-[#111520] hover:bg-slate-50 dark:hover:bg-slate-800 text-slate-800 dark:text-slate-100 font-semibold text-sm shadow-xs transition-all"
              >
                <span>Log In</span>
              </Link>
            </div>

            <div className="pt-4 flex flex-wrap items-center gap-x-6 gap-y-2 text-xs font-medium text-slate-500 dark:text-slate-400">
              <span className="inline-flex items-center gap-1.5">
                <SearchCheckIcon className="w-4 h-4 text-emerald-500" />
                Resume skill extraction
              </span>
              <span className="inline-flex items-center gap-1.5">
                <TargetIcon className="w-4 h-4 text-indigo-500" />
                Role-calibrated readiness
              </span>
              <span className="inline-flex items-center gap-1.5">
                <Code2Icon className="w-4 h-4 text-amber-500" />
                Isolated Docker execution
              </span>
            </div>
          </div>

          {/* Right Preview Card */}
          <div className="lg:col-span-5 animate-fade-in">
            <div className="rounded-2xl border border-slate-200/90 dark:border-slate-800 bg-white dark:bg-[#111520] p-6 shadow-xl shadow-slate-200/50 dark:shadow-none space-y-5">
              <div className="flex items-center justify-between pb-4 border-b border-slate-100 dark:border-slate-800">
                <div>
                  <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                    Live Readiness Preview
                  </p>
                  <p className="text-base font-bold text-slate-900 dark:text-white mt-0.5">
                    Software Engineer Track
                  </p>
                </div>
                <ProgressRing
                  value={78}
                  size={60}
                  strokeWidth={6}
                  colorClass="text-emerald-500"
                />
              </div>

              <div className="space-y-3">
                {[
                  { name: "Arrays & Hashing", pct: 86, bar: "bg-emerald-500", label: "Strong" },
                  { name: "SQL & Databases", pct: 64, bar: "bg-amber-500", label: "Intermediate" },
                  { name: "Dynamic Programming", pct: 38, bar: "bg-rose-500", label: "Priority Gap" },
                ].map((row) => (
                  <div
                    key={row.name}
                    className="rounded-xl border border-slate-100 dark:border-slate-800 bg-slate-50/80 dark:bg-[#161b28] p-3"
                  >
                    <div className="flex items-center justify-between text-xs mb-1.5">
                      <span className="font-semibold text-slate-800 dark:text-slate-100">
                        {row.name}
                      </span>
                      <span className="font-semibold text-slate-500 dark:text-slate-400">
                        {row.label} · {row.pct}%
                      </span>
                    </div>
                    <div className="h-1.5 w-full rounded-full bg-slate-200 dark:bg-slate-800 overflow-hidden">
                      <div
                        className={`h-full rounded-full ${row.bar}`}
                        style={{ width: `${row.pct}%` }}
                      />
                    </div>
                  </div>
                ))}
              </div>

              <div className="rounded-xl bg-indigo-50 dark:bg-indigo-950/50 border border-indigo-200/70 dark:border-indigo-800/60 p-3.5 flex items-center justify-between">
                <div>
                  <p className="text-xs font-semibold text-indigo-800 dark:text-indigo-200">
                    Next Recommended Action
                  </p>
                  <p className="text-[11px] text-indigo-600 dark:text-indigo-400 mt-0.5">
                    Revisit Recursion → Dynamic Programming
                  </p>
                </div>
                <span className="px-2.5 py-1 rounded-lg bg-indigo-600 text-white text-[11px] font-semibold">
                  15 min
                </span>
              </div>
            </div>
          </div>
        </section>

        {/* Feature Grid */}
        <section className="max-w-6xl mx-auto px-4 sm:px-6 pb-20">
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
            {features.map((f) => (
              <div
                key={f.title}
                className="rounded-2xl border border-slate-200/80 dark:border-slate-800 bg-white dark:bg-[#111520] p-6 shadow-sm hover:shadow-md hover:-translate-y-0.5 transition-all duration-200 space-y-3"
              >
                <div
                  className={`w-10 h-10 rounded-xl flex items-center justify-center ${f.bg}`}
                >
                  {f.icon}
                </div>
                <h2 className="text-sm font-bold text-slate-900 dark:text-white">
                  {f.title}
                </h2>
                <p className="text-xs text-slate-500 dark:text-slate-400 leading-relaxed">
                  {f.desc}
                </p>
              </div>
            ))}
          </div>
        </section>
      </main>

      {/* Footer */}
      <footer className="border-t border-slate-200/80 dark:border-slate-800 py-6 px-4 sm:px-6">
        <div className="max-w-6xl mx-auto flex flex-col sm:flex-row items-center justify-between gap-3 text-xs text-slate-500 dark:text-slate-400">
          <span>SkillTwin — Adaptive Technical Interview Readiness</span>
          <div className="flex items-center gap-4">
            <Link href="/login" className="hover:text-indigo-600 dark:hover:text-indigo-400">
              Sign In
            </Link>
            <Link href="/onboarding" className="hover:text-indigo-600 dark:hover:text-indigo-400">
              Get Started
            </Link>
          </div>
        </div>
      </footer>
    </div>
  );
}
