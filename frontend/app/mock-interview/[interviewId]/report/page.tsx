"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { getDevUserId } from "../../../../services/devSession";
import { getMockInterviewReport, MockInterviewReport } from "../../../../services/api";
import { AppShell } from "../../../../components/layout/AppShell";
import { ProgressRing } from "../../../../components/ui/ProgressRing";

const EVAL_BADGE: Record<string, string> = {
  EVALUATED: "bg-emerald-50 dark:bg-emerald-900/30 text-emerald-700 dark:text-emerald-300 border-emerald-200 dark:border-emerald-800",
  PARTIALLY_ASSESSABLE: "bg-amber-50 dark:bg-amber-900/30 text-amber-700 dark:text-amber-300 border-amber-200 dark:border-amber-800",
  INSUFFICIENT_EVIDENCE: "bg-slate-100 dark:bg-white/10 text-slate-700 dark:text-slate-300 border-slate-300 dark:border-white/20",
  UNANSWERED: "bg-slate-100 dark:bg-white/5 text-slate-500 dark:text-slate-400 border-slate-200 dark:border-white/10",
  EVALUATION_FAILED: "bg-rose-50 dark:bg-rose-900/30 text-rose-700 dark:text-rose-300 border-rose-200 dark:border-rose-800",
};

export default function MockInterviewReportPage() {
  const params = useParams();
  const router = useRouter();
  const interviewId = Number(params.interviewId);

  const [report, setReport] = useState<MockInterviewReport | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const uid = getDevUserId();
    if (!uid) {
      router.push("/login");
      return;
    }

    getMockInterviewReport(interviewId, uid)
      .then((data) => {
        setReport(data);
        setLoading(false);
      })
      .catch((err) => {
        setError(err instanceof Error ? err.message : "Failed to load interview report");
        setLoading(false);
      });
  }, [interviewId, router]);

  if (loading) {
    return (
      <AppShell>
        <div className="flex items-center justify-center min-h-[60vh] text-slate-500 dark:text-slate-400 animate-pulse">
          Loading interview report…
        </div>
      </AppShell>
    );
  }

  if (error || !report) {
    return (
      <AppShell>
        <div className="max-w-xl mx-auto mt-10 bg-white dark:bg-[#13141a] border border-rose-200 dark:border-rose-900/40 rounded-2xl p-6 text-center space-y-4">
          <p className="text-rose-700 dark:text-rose-300 font-semibold">{error || "Report not found"}</p>
          <Link href="/mock-interview" className="text-sm font-semibold text-indigo-600 dark:text-indigo-400 hover:underline">
            ← Back to Mock Interviews
          </Link>
        </div>
      </AppShell>
    );
  }

  const scorePct = report.score_percentage !== null ? Math.round(report.score_percentage) : 0;

  return (
    <AppShell>
      <div className="space-y-6 animate-fade-in">
        {/* Header */}
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold text-slate-900 dark:text-white">Mock Interview Report</h1>
            <p className="text-sm text-slate-500 dark:text-slate-400 mt-0.5 capitalize">
              {report.role_name || "Technical"} · {report.interview_type.replace("_", " ")} · {report.difficulty}
            </p>
          </div>
          <div className="flex items-center gap-3">
            <Link
              href="/mock-interview/history"
              className="px-4 py-2 rounded-xl border border-slate-200 dark:border-white/10 bg-white dark:bg-white/5 text-slate-700 dark:text-slate-300 text-sm font-semibold hover:bg-slate-50 dark:hover:bg-white/10"
            >
              History
            </Link>
            <Link
              href="/mock-interview"
              className="px-4 py-2 rounded-xl bg-indigo-600 text-white text-sm font-semibold hover:bg-indigo-700 shadow-sm"
            >
              New Mock Interview
            </Link>
          </div>
        </div>

        {/* Overview + Score Ring */}
        <div className="bg-white dark:bg-[#13141a] rounded-2xl border border-slate-200 dark:border-white/5 p-6 shadow-sm space-y-5">
          <div className="flex flex-col sm:flex-row items-center gap-6">
            <div className="flex-shrink-0">
              <ProgressRing
                value={scorePct}
                size={96}
                strokeWidth={9}
                colorClass={scorePct >= 70 ? "text-emerald-500" : scorePct >= 50 ? "text-amber-500" : "text-rose-500"}
              />
            </div>
            <div className="flex-1 text-center sm:text-left space-y-2">
              {report.overall_score !== null ? (
                <p className="text-2xl font-extrabold text-indigo-600 dark:text-indigo-400">
                  {report.overall_score} / {report.max_possible_score} ({report.score_percentage}%)
                </p>
              ) : (
                <p className="text-sm font-bold text-amber-700 dark:text-amber-400">
                  Score Not Assigned (Insufficient Assessable Answers)
                </p>
              )}
              <p className="text-xs text-slate-500 dark:text-slate-400">
                Status: {report.status} · Duration: {Math.round(report.actual_duration_seconds / 60)}m / {report.duration_minutes}m
              </p>
              <p className="text-xs text-slate-600 dark:text-slate-300 bg-slate-50 dark:bg-white/5 border border-slate-200 dark:border-white/10 rounded-xl p-3">
                {report.score_justification}
              </p>
            </div>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
            <div className="p-3 rounded-xl bg-slate-50 dark:bg-white/5 border border-slate-200 dark:border-white/10">
              <span className="text-slate-500 dark:text-slate-400 block">Total Questions</span>
              <span className="text-lg font-bold text-slate-900 dark:text-white">{report.total_questions}</span>
            </div>
            <div className="p-3 rounded-xl bg-emerald-50 dark:bg-emerald-900/20 border border-emerald-200 dark:border-emerald-900/40">
              <span className="text-emerald-700 dark:text-emerald-400 block">Answered</span>
              <span className="text-lg font-bold text-emerald-900 dark:text-emerald-300">{report.answered_count}</span>
            </div>
            <div className="p-3 rounded-xl bg-slate-50 dark:bg-white/5 border border-slate-200 dark:border-white/10">
              <span className="text-slate-500 dark:text-slate-400 block">Unanswered</span>
              <span className="text-lg font-bold text-slate-900 dark:text-white">{report.unanswered_count}</span>
            </div>
            <div className="p-3 rounded-xl bg-indigo-50 dark:bg-indigo-900/20 border border-indigo-200 dark:border-indigo-900/40">
              <span className="text-indigo-700 dark:text-indigo-400 block">Assessable</span>
              <span className="text-lg font-bold text-indigo-900 dark:text-indigo-300">{report.assessable_count}</span>
            </div>
          </div>
        </div>

        {/* Insights */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <div className="bg-white dark:bg-[#13141a] rounded-2xl border border-slate-200 dark:border-white/5 p-5 space-y-2 shadow-sm">
            <h3 className="text-sm font-bold text-emerald-700 dark:text-emerald-400">Strengths</h3>
            {report.strengths.length === 0 ? (
              <p className="text-xs text-slate-500 dark:text-slate-400">No high-scoring areas identified yet.</p>
            ) : (
              <ul className="text-xs text-slate-700 dark:text-slate-300 list-disc pl-4 space-y-1">
                {report.strengths.map((s, idx) => <li key={idx}>{s}</li>)}
              </ul>
            )}
          </div>
          <div className="bg-white dark:bg-[#13141a] rounded-2xl border border-slate-200 dark:border-white/5 p-5 space-y-2 shadow-sm">
            <h3 className="text-sm font-bold text-rose-700 dark:text-rose-400">Weak Areas</h3>
            {report.weak_areas.length === 0 ? (
              <p className="text-xs text-slate-500 dark:text-slate-400">No weak areas flagged.</p>
            ) : (
              <ul className="text-xs text-slate-700 dark:text-slate-300 list-disc pl-4 space-y-1">
                {report.weak_areas.map((w, idx) => <li key={idx}>{w}</li>)}
              </ul>
            )}
          </div>
          <div className="bg-white dark:bg-[#13141a] rounded-2xl border border-slate-200 dark:border-white/5 p-5 space-y-2 shadow-sm">
            <h3 className="text-sm font-bold text-indigo-700 dark:text-indigo-400">Suggested Next Steps</h3>
            <ul className="text-xs text-slate-700 dark:text-slate-300 list-disc pl-4 space-y-1">
              {report.suggested_next_steps.map((n, idx) => <li key={idx}>{n}</li>)}
            </ul>
          </div>
        </div>

        {/* Per-Question Breakdown */}
        <div className="space-y-3">
          <h3 className="text-base font-bold text-slate-900 dark:text-white">Per-Question Breakdown</h3>
          {report.per_question_evaluations.map((q) => (
            <div key={q.interview_question_id} className="bg-white dark:bg-[#13141a] rounded-2xl border border-slate-200 dark:border-white/5 p-5 space-y-3 shadow-sm">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span className="text-xs font-bold text-slate-500 dark:text-slate-400">Q{q.sequence_number}</span>
                  <span className="text-xs px-2 py-0.5 rounded bg-slate-100 dark:bg-white/10 text-slate-700 dark:text-slate-300 capitalize">{q.difficulty}</span>
                  <span className={`text-xs font-bold px-2.5 py-0.5 rounded-full border ${EVAL_BADGE[q.evaluation_status] || "bg-slate-100 text-slate-700"}`}>
                    {q.evaluation_status}
                  </span>
                </div>
                {q.score !== null && (
                  <span className="text-sm font-bold text-slate-900 dark:text-white">{q.score} / {q.max_score}</span>
                )}
              </div>

              <p className="text-sm font-semibold text-slate-900 dark:text-white">{q.question_text}</p>

              <div className="bg-slate-50 dark:bg-white/5 border border-slate-200 dark:border-white/10 rounded-xl p-3 text-xs text-slate-700 dark:text-slate-300">
                <strong>Your Answer:</strong> {q.answer_text || "(Unanswered)"}
              </div>

              {typeof q.feedback.reference_explanation === "string" && q.feedback.reference_explanation && (
                <div className="bg-indigo-50/50 dark:bg-indigo-950/30 border border-indigo-200 dark:border-indigo-900/40 rounded-xl p-3 text-xs text-indigo-900 dark:text-indigo-200">
                  <strong>Reference Explanation:</strong> {q.feedback.reference_explanation}
                </div>
              )}
            </div>
          ))}
        </div>
      </div>
    </AppShell>
  );
}
