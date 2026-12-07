"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { getDevUserId } from "../../../../services/devSession";
import {
  getTimedPracticeReport,
  TimedPracticeReport,
} from "../../../../services/api";
import { AppShell } from "../../../../components/layout/AppShell";

function formatTime(secs: number) {
  const m = Math.floor(secs / 60);
  const s = secs % 60;
  return `${m.toString().padStart(2, "0")}:${s.toString().padStart(2, "0")}`;
}

export default function TimedPracticeReportPage() {
  const params = useParams();
  const router = useRouter();
  const sessionId = Number(params.sessionId);

  const [report, setReport] = useState<TimedPracticeReport | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const userId = getDevUserId();
    if (!userId) {
      router.replace("/onboarding");
      return;
    }
    if (!sessionId || isNaN(sessionId)) {
      setError("Invalid timed practice session ID.");
      setLoading(false);
      return;
    }

    setLoading(true);
    setError(null);
    getTimedPracticeReport(sessionId, userId)
      .then((data) => setReport(data))
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load timed practice report"))
      .finally(() => setLoading(false));
  }, [sessionId, router]);

  return (
    <AppShell>
      <div className="space-y-6 animate-fade-in">
        <div className="flex items-center justify-between flex-wrap gap-4">
          <div>
            <span className="text-xs font-bold uppercase tracking-wider text-slate-400 dark:text-slate-500">
              Performance Report · Session #{isNaN(sessionId) ? "—" : sessionId}
            </span>
            <h1 className="text-2xl font-bold text-slate-900 dark:text-white mt-0.5">
              Timed Practice Analytics
            </h1>
          </div>
          <Link
            href="/timed-practice"
            className="py-2 px-4 rounded-xl border border-slate-200 dark:border-white/10 hover:bg-slate-50 dark:hover:bg-white/5 text-xs font-bold text-slate-700 dark:text-slate-300 transition-colors"
          >
            ← Back to Timed Practice
          </Link>
        </div>

        {loading && (
          <div className="bg-white dark:bg-[#13141a] rounded-2xl border border-slate-200 dark:border-white/5 p-12 text-center text-slate-500 dark:text-slate-400 animate-pulse">
            Loading timed practice report…
          </div>
        )}

        {error && !loading && (
          <div className="bg-rose-50 dark:bg-rose-900/20 border border-rose-200 dark:border-rose-900/40 rounded-2xl p-6 text-rose-700 dark:text-rose-400 text-sm space-y-3">
            <p className="font-semibold">Unable to load report</p>
            <p>{error}</p>
            <Link href="/timed-practice" className="inline-block text-xs font-bold underline">
              Return to Timed Practice →
            </Link>
          </div>
        )}

        {report && !loading && (
          <div className="bg-white dark:bg-[#13141a] rounded-2xl border border-slate-200 dark:border-white/5 p-6 shadow-sm space-y-6">
            <div className="flex items-center justify-between flex-wrap gap-3 pb-4 border-b border-slate-100 dark:border-white/5">
              <div className="flex items-center gap-2.5 flex-wrap">
                <span
                  className={`text-xs font-bold px-3 py-1 rounded-full uppercase tracking-wide ${
                    report.status === "COMPLETED"
                      ? "bg-emerald-100 dark:bg-emerald-900/30 text-emerald-800 dark:text-emerald-300"
                      : report.status === "EXPIRED"
                      ? "bg-amber-100 dark:bg-amber-900/30 text-amber-800 dark:text-amber-300"
                      : "bg-slate-100 dark:bg-white/10 text-slate-700 dark:text-slate-300"
                  }`}
                >
                  {report.status}
                </span>
                <span className="text-xs text-slate-500 dark:text-slate-400">
                  Started: {new Date(report.started_at).toLocaleString()}
                  {report.completed_at ? ` · Finished: ${new Date(report.completed_at).toLocaleString()}` : ""}
                </span>
              </div>
              <span className="text-xs font-semibold text-slate-500 dark:text-slate-400">
                {report.questions_attempted} answered · {report.questions_skipped} skipped · {report.total_questions} total
              </span>
            </div>

            <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
              <div className="p-4 rounded-xl border border-slate-200 dark:border-white/10 bg-slate-50 dark:bg-white/5">
                <span className="text-xs font-bold text-slate-500 dark:text-slate-400 uppercase">Accuracy</span>
                <p className="text-2xl font-bold text-indigo-600 dark:text-indigo-400 mt-1">{report.accuracy_percentage}%</p>
                <span className="text-[11px] text-slate-400">{report.correct_count} / {report.questions_attempted} correct ({report.incorrect_count} incorrect)</span>
              </div>
              <div className="p-4 rounded-xl border border-slate-200 dark:border-white/10 bg-slate-50 dark:bg-white/5">
                <span className="text-xs font-bold text-slate-500 dark:text-slate-400 uppercase">Elapsed</span>
                <p className="text-2xl font-bold text-slate-900 dark:text-white mt-1">{formatTime(report.actual_elapsed_seconds)}</p>
                <span className="text-[11px] text-slate-400">of {formatTime(report.total_duration_seconds)}</span>
              </div>
              <div className="p-4 rounded-xl border border-slate-200 dark:border-white/10 bg-slate-50 dark:bg-white/5">
                <span className="text-xs font-bold text-slate-500 dark:text-slate-400 uppercase">Avg Response</span>
                <p className="text-2xl font-bold text-slate-900 dark:text-white mt-1">{report.average_response_time_seconds}s</p>
                <span className="text-[11px] text-slate-400">Median: {report.median_response_time_seconds}s</span>
              </div>
              <div className="p-4 rounded-xl border border-slate-200 dark:border-white/10 bg-slate-50 dark:bg-white/5">
                <span className="text-xs font-bold text-slate-500 dark:text-slate-400 uppercase">Fast / Slow</span>
                <p className="text-xl font-bold text-slate-900 dark:text-white mt-1">
                  {report.fastest_response_seconds ?? "—"}s / {report.slowest_response_seconds ?? "—"}s
                </p>
                <span className="text-[11px] text-slate-400">Skipped: {report.questions_skipped}</span>
              </div>
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              {report.per_skill_performance.length > 0 && (
                <div className="space-y-3">
                  <h2 className="text-sm font-bold text-slate-900 dark:text-white uppercase tracking-wide">Skill Breakdown</h2>
                  <div className="overflow-x-auto rounded-xl border border-slate-200 dark:border-white/10">
                    <table className="w-full text-left text-xs">
                      <thead className="bg-slate-50 dark:bg-white/5 text-slate-700 dark:text-slate-300 font-bold border-b border-slate-200 dark:border-white/10">
                        <tr>
                          <th className="p-3">Skill</th>
                          <th className="p-3 text-center">Attempted</th>
                          <th className="p-3 text-center">Accuracy</th>
                          <th className="p-3 text-right">Avg Time</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100 dark:divide-white/5">
                        {report.per_skill_performance.map((sp) => (
                          <tr key={`sp-${sp.skill_id}`}>
                            <td className="p-3 font-semibold text-slate-900 dark:text-white">{sp.skill_name}</td>
                            <td className="p-3 text-center text-slate-600 dark:text-slate-400">{sp.attempted} / {sp.total_questions}</td>
                            <td className="p-3 text-center">
                              <span className={`font-bold ${sp.accuracy_percentage >= 70 ? "text-emerald-600 dark:text-emerald-400" : "text-amber-600 dark:text-amber-400"}`}>
                                {sp.accuracy_percentage}%
                              </span>
                            </td>
                            <td className="p-3 text-right font-mono text-slate-600 dark:text-slate-400">{sp.avg_response_time_seconds}s</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}

              {report.per_difficulty_performance.length > 0 && (
                <div className="space-y-3">
                  <h2 className="text-sm font-bold text-slate-900 dark:text-white uppercase tracking-wide">Difficulty Breakdown</h2>
                  <div className="overflow-x-auto rounded-xl border border-slate-200 dark:border-white/10">
                    <table className="w-full text-left text-xs">
                      <thead className="bg-slate-50 dark:bg-white/5 text-slate-700 dark:text-slate-300 font-bold border-b border-slate-200 dark:border-white/10">
                        <tr>
                          <th className="p-3">Difficulty</th>
                          <th className="p-3 text-center">Attempted</th>
                          <th className="p-3 text-center">Accuracy</th>
                          <th className="p-3 text-right">Avg Time</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100 dark:divide-white/5">
                        {report.per_difficulty_performance.map((dp) => (
                          <tr key={`dp-${dp.difficulty}`}>
                            <td className="p-3 font-semibold text-slate-900 dark:text-white capitalize">{dp.difficulty}</td>
                            <td className="p-3 text-center text-slate-600 dark:text-slate-400">{dp.attempted} / {dp.total_questions}</td>
                            <td className="p-3 text-center">
                              <span className={`font-bold ${dp.accuracy_percentage >= 70 ? "text-emerald-600 dark:text-emerald-400" : "text-amber-600 dark:text-amber-400"}`}>
                                {dp.accuracy_percentage}%
                              </span>
                            </td>
                            <td className="p-3 text-right font-mono text-slate-600 dark:text-slate-400">{dp.avg_response_time_seconds}s</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}
            </div>

            {report.per_question_timing.length > 0 && (
              <div className="space-y-3">
                <h2 className="text-sm font-bold text-slate-900 dark:text-white uppercase tracking-wide">Per-Question Timing</h2>
                <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-5 gap-3">
                  {report.per_question_timing.map((qt, idx) => (
                    <div
                      key={`qt-${qt.question_id}`}
                      className={`p-3 rounded-xl border text-xs ${
                        !qt.is_answered
                          ? "bg-slate-50 dark:bg-white/5 border-slate-200 dark:border-white/10 text-slate-500"
                          : qt.is_correct
                          ? "bg-emerald-50/70 dark:bg-emerald-900/15 border-emerald-200 dark:border-emerald-900/40 text-emerald-800 dark:text-emerald-300"
                          : "bg-rose-50/70 dark:bg-rose-900/15 border-rose-200 dark:border-rose-900/40 text-rose-800 dark:text-rose-300"
                      }`}
                    >
                      <div className="flex items-center justify-between font-bold">
                        <span>Q{idx + 1}</span>
                        <span>{!qt.is_answered ? "Skipped" : qt.is_correct ? "✓ Correct" : "✗ Wrong"}</span>
                      </div>
                      <p className="font-mono mt-1 opacity-80">{qt.time_spent_seconds}s</p>
                    </div>
                  ))}
                </div>
              </div>
            )}

            <div className="p-4 rounded-xl bg-amber-50 dark:bg-amber-900/15 border border-amber-200 dark:border-amber-900/40 text-xs text-amber-800 dark:text-amber-400 leading-relaxed">
              <strong>Methodology Note:</strong> {report.methodology_disclaimer}
            </div>
          </div>
        )}
      </div>
    </AppShell>
  );
}
