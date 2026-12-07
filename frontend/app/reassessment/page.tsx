"use client";

import { useState, useEffect, Suspense } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import Link from "next/link";
import { getDevUserId } from "../../services/devSession";
import {
  getRemediationPlans,
  RemediationPlanListItem,
  startReassessment,
  getReassessment,
  submitReassessmentResponse,
  completeReassessment,
  getReassessmentHistory,
  getReassessmentReport,
  ReassessmentAttempt,
  ReassessmentComparisonReport,
  ReassessmentHistoryItem,
  PracticeQuestion,
} from "../../services/api";
import { AppShell } from "../../components/layout/AppShell";

function ComparisonBadge({ status }: { status: string }) {
  if (status === "ESTIMATED_IMPROVEMENT") return <span className="inline-block text-xs font-bold px-3 py-1 rounded-full bg-emerald-100 dark:bg-emerald-900/30 text-emerald-800 dark:text-emerald-400 uppercase tracking-wide">✓ Estimated Improvement</span>;
  if (status === "POSSIBLE_DECLINE") return <span className="inline-block text-xs font-bold px-3 py-1 rounded-full bg-rose-100 dark:bg-rose-900/30 text-rose-800 dark:text-rose-400 uppercase tracking-wide">⚠ Possible Decline</span>;
  if (status === "INSUFFICIENT_COMPARISON_EVIDENCE") return <span className="inline-block text-xs font-bold px-3 py-1 rounded-full bg-amber-100 dark:bg-amber-900/30 text-amber-800 dark:text-amber-400 uppercase tracking-wide">⏳ Insufficient Evidence</span>;
  if (status === "PENDING") return <span className="inline-block text-xs font-bold px-3 py-1 rounded-full bg-indigo-100 dark:bg-indigo-900/30 text-indigo-700 dark:text-indigo-400 uppercase tracking-wide">In Progress</span>;
  return <span className="inline-block text-xs font-bold px-3 py-1 rounded-full bg-slate-100 dark:bg-white/10 text-slate-700 dark:text-slate-300 uppercase tracking-wide">Stable</span>;
}

function ReassessmentContent() {
  const router = useRouter();
  const searchParams = useSearchParams();

  const [plans, setPlans] = useState<RemediationPlanListItem[]>([]);
  const [selectedPlanId, setSelectedPlanId] = useState<number | null>(null);
  const [history, setHistory] = useState<ReassessmentHistoryItem[]>([]);
  const [activeAttempt, setActiveAttempt] = useState<ReassessmentAttempt | null>(null);
  const [report, setReport] = useState<ReassessmentComparisonReport | null>(null);

  const [currentQuestionIndex, setCurrentQuestionIndex] = useState(0);
  const [selectedAnswer, setSelectedAnswer] = useState<string>("");
  const [submitting, setSubmitting] = useState(false);
  const [starting, setStarting] = useState(false);
  const [completing, setCompleting] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [answeredQuestionIds, setAnsweredQuestionIds] = useState<Set<number>>(new Set());

  useEffect(() => {
    const userId = getDevUserId();
    if (!userId) { router.replace("/onboarding"); return; }

    setLoading(true);
    setError(null);
    Promise.allSettled([getRemediationPlans(userId), getReassessmentHistory(userId)])
      .then(([plansRes, historyRes]) => {
        const errors: string[] = [];

        if (plansRes.status === "fulfilled") {
          const plansData = plansRes.value;
          setPlans(plansData);

          const queryPlanId = searchParams.get("plan_id");
          if (queryPlanId) {
            const pid = parseInt(queryPlanId, 10);
            if (!isNaN(pid) && plansData.some((p) => p.id === pid)) setSelectedPlanId(pid);
          } else if (plansData.length > 0) {
            setSelectedPlanId(plansData[0].id);
          }
        } else {
          setPlans([]);
          errors.push(`Remediation plans: ${plansRes.reason instanceof Error ? plansRes.reason.message : "Failed to load"}`);
        }

        if (historyRes.status === "fulfilled") {
          setHistory(historyRes.value);
        } else {
          setHistory([]);
          errors.push(`Reassessment history: ${historyRes.reason instanceof Error ? historyRes.reason.message : "Failed to load"}`);
        }

        const queryAttemptId = searchParams.get("attempt_id");
        if (queryAttemptId) {
          const aid = parseInt(queryAttemptId, 10);
          if (!isNaN(aid)) { loadExistingAttempt(aid, userId); }
        }

        if (errors.length > 0) {
          setError(errors.join(" | "));
        }
      })
      .finally(() => setLoading(false));
  }, [router, searchParams]);

  const loadExistingAttempt = async (attemptId: number, userId: number) => {
    try {
      const att = await getReassessment(attemptId, userId);
      if (att.status === "COMPLETED") {
        const rep = await getReassessmentReport(attemptId, userId);
        setReport(rep);
        setActiveAttempt(null);
      } else {
        setActiveAttempt(att);
        setReport(null);
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to load reassessment");
    }
  };

  const handleStartReassessment = async () => {
    if (!selectedPlanId) return;
    const userId = getDevUserId();
    if (!userId) return;

    setStarting(true);
    setError(null);
    setReport(null);
    try {
      const attempt = await startReassessment(selectedPlanId, userId, 10);
      setActiveAttempt(attempt);
      setCurrentQuestionIndex(0);
      setSelectedAnswer("");
      setAnsweredQuestionIds(new Set());
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to start reassessment");
    } finally {
      setStarting(false);
    }
  };

  const handleSubmitAnswer = async () => {
    if (!activeAttempt || !selectedAnswer) return;
    const userId = getDevUserId();
    if (!userId) return;

    const currentQ: PracticeQuestion = activeAttempt.questions[currentQuestionIndex];
    if (answeredQuestionIds.has(currentQ.id)) {
      if (currentQuestionIndex < activeAttempt.questions.length - 1) {
        setCurrentQuestionIndex((i) => i + 1);
        setSelectedAnswer("");
      }
      return;
    }

    setSubmitting(true);
    try {
      await submitReassessmentResponse(activeAttempt.id, userId, { question_id: currentQ.id, answer_text: selectedAnswer });
      setAnsweredQuestionIds((prev) => new Set(prev).add(currentQ.id));

      if (currentQuestionIndex < activeAttempt.questions.length - 1) {
        setCurrentQuestionIndex((i) => i + 1);
        setSelectedAnswer("");
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Submit failed");
    } finally {
      setSubmitting(false);
    }
  };

  const handleCompleteReassessment = async () => {
    if (!activeAttempt) return;
    const userId = getDevUserId();
    if (!userId) return;

    setCompleting(true);
    try {
      await completeReassessment(activeAttempt.id, userId);
      const rep = await getReassessmentReport(activeAttempt.id, userId);
      setReport(rep);
      setActiveAttempt(null);
      const updatedHistory = await getReassessmentHistory(userId);
      setHistory(updatedHistory);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Complete failed");
    } finally {
      setCompleting(false);
    }
  };

  const handleOpenHistoricalReport = async (attemptId: number) => {
    const userId = getDevUserId();
    if (!userId) return;
    try {
      const rep = await getReassessmentReport(attemptId, userId);
      setReport(rep);
      setActiveAttempt(null);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to load report");
    }
  };

  const currentQ = activeAttempt?.questions[currentQuestionIndex];
  const totalQs = activeAttempt?.questions.length ?? 0;
  const answeredCount = answeredQuestionIds.size;
  const qProgress = totalQs > 0 ? Math.round((answeredCount / totalQs) * 100) : 0;

  return (
    <AppShell>
      <div className="space-y-6 animate-fade-in">
        {/* Header */}
        <div>
          <h1 className="text-2xl font-bold text-slate-900 dark:text-white">Reassessment Engine</h1>
          <p className="text-sm text-slate-500 dark:text-slate-400 mt-0.5">Measure knowledge improvement after completing your remediation plan</p>
        </div>

        {error && (
          <div className="bg-rose-50 dark:bg-rose-900/20 border border-rose-200 dark:border-rose-900/40 rounded-xl p-4 text-rose-700 dark:text-rose-400 text-sm">{error}</div>
        )}

        {!activeAttempt && !report && (
          <div className="bg-white dark:bg-[#13141a] rounded-2xl border border-slate-200 dark:border-white/5 shadow-sm p-6 space-y-4">
            <h2 className="font-bold text-slate-900 dark:text-white">Start Reassessment</h2>
            {loading ? (
              <p className="text-sm text-slate-500 dark:text-slate-400 animate-pulse">Loading remediation plans…</p>
            ) : plans.length === 0 && !error ? (
              <div className="rounded-xl border border-slate-200 dark:border-white/10 bg-slate-50 dark:bg-white/5 p-4 flex flex-wrap items-center justify-between gap-3">
                <p className="text-sm text-slate-600 dark:text-slate-400">
                  No eligible remediation plans found yet. Create a remediation plan first to run a post-remediation reassessment.
                </p>
                <Link
                  href="/remediation"
                  className="px-4 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white font-semibold text-xs transition-colors"
                >
                  Go to Remediation →
                </Link>
              </div>
            ) : (
              <div className="flex items-center gap-3 flex-wrap">
                <div className="flex items-center gap-2">
                  <label className="text-xs font-semibold text-slate-500 dark:text-slate-400 uppercase whitespace-nowrap">Remediation Plan:</label>
                  <select
                    value={selectedPlanId ?? ""}
                    onChange={(e) => setSelectedPlanId(Number(e.target.value))}
                    className="px-3.5 py-2 rounded-xl border border-slate-200 dark:border-white/10 bg-white dark:bg-[#1a1b22] text-sm font-semibold text-slate-800 dark:text-slate-200 focus:outline-none focus:ring-2 focus:ring-indigo-500"
                  >
                    {plans.length === 0 && <option value="">Unavailable (API error)</option>}
                    {plans.map((p) => <option key={p.id} value={p.id}>Plan #{p.id} – {p.target_skill_name} ({p.status})</option>)}
                  </select>
                </div>
                <button
                  onClick={handleStartReassessment}
                  disabled={starting || !selectedPlanId}
                  className="px-5 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white font-bold text-sm shadow-md shadow-indigo-500/20 disabled:opacity-50 transition-all"
                >
                  {starting ? "Starting…" : "Start Reassessment →"}
                </button>
              </div>
            )}
          </div>
        )}

        {/* Active reassessment question flow */}
        {activeAttempt && currentQ && (
          <div className="max-w-4xl mx-auto space-y-5">
            {/* Progress */}
            <div className="space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-sm font-semibold text-slate-700 dark:text-slate-300">Reassessment for: <strong>{activeAttempt.target_skill_name}</strong></span>
                <span className="text-sm text-slate-500 dark:text-slate-400">{currentQuestionIndex + 1}/{totalQs}</span>
              </div>
              <div className="h-2 rounded-full bg-slate-100 dark:bg-white/10 overflow-hidden">
                <div className="h-full rounded-full bg-indigo-600 transition-all duration-300" style={{ width: `${qProgress}%` }} />
              </div>
            </div>

            {/* Question card */}
            <div className="bg-white dark:bg-[#13141a] rounded-2xl border border-slate-200 dark:border-white/5 shadow-sm p-6 space-y-4">
              <span className={`text-xs font-bold px-2.5 py-1 rounded-full uppercase ${
                currentQ.difficulty === "easy" ? "bg-emerald-50 dark:bg-emerald-900/30 text-emerald-700 dark:text-emerald-400"
                : currentQ.difficulty === "hard" ? "bg-rose-50 dark:bg-rose-900/30 text-rose-700 dark:text-rose-400"
                : "bg-amber-50 dark:bg-amber-900/30 text-amber-700 dark:text-amber-400"
              }`}>{currentQ.difficulty}</span>

              <h2 className="text-base font-semibold text-slate-900 dark:text-white leading-relaxed">{currentQ.question_text}</h2>

              {currentQ.options && (
                <div className="space-y-2.5">
                  {currentQ.options.map((opt, idx) => (
                    <button
                      key={idx}
                      onClick={() => setSelectedAnswer(opt)}
                      className={`w-full text-left p-3.5 rounded-xl border transition-all text-sm font-medium ${
                        selectedAnswer === opt
                          ? "bg-indigo-50 dark:bg-indigo-900/30 border-indigo-500 ring-1 ring-indigo-500 text-indigo-700 dark:text-indigo-300"
                          : "bg-slate-50 dark:bg-white/5 border-slate-200 dark:border-white/10 text-slate-700 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-white/10"
                      }`}
                    >
                      <span className="flex items-center gap-3">
                        <span className={`w-6 h-6 rounded-full border-2 flex items-center justify-center text-xs font-bold flex-shrink-0 ${selectedAnswer === opt ? "border-indigo-500 bg-indigo-500 text-white" : "border-slate-300 dark:border-white/20 text-slate-400"}`}>
                          {String.fromCharCode(65 + idx)}
                        </span>
                        {opt}
                      </span>
                    </button>
                  ))}
                </div>
              )}

              <div className="flex justify-between items-center pt-2">
                <button
                  onClick={handleCompleteReassessment}
                  disabled={completing}
                  className="text-xs text-slate-500 dark:text-slate-400 hover:text-slate-700 dark:hover:text-slate-200 font-medium transition-colors"
                >
                  {completing ? "Finishing…" : "Finish & Get Report →"}
                </button>
                <button
                  onClick={handleSubmitAnswer}
                  disabled={!selectedAnswer || submitting}
                  className={`px-6 py-2.5 rounded-xl font-bold text-sm transition-all ${selectedAnswer && !submitting ? "bg-indigo-600 hover:bg-indigo-700 text-white shadow-md" : "bg-slate-100 dark:bg-white/5 text-slate-400 dark:text-slate-600 cursor-not-allowed"}`}
                >
                  {submitting ? "Submitting…" : currentQuestionIndex < totalQs - 1 ? "Next →" : "Submit All"}
                </button>
              </div>
            </div>
          </div>
        )}

        {/* Comparison report */}
        {report && (
          <div className="space-y-5">
            <div className="bg-white dark:bg-[#13141a] rounded-2xl border border-slate-200 dark:border-white/5 shadow-sm p-6 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h2 className="text-lg font-bold text-slate-900 dark:text-white">Reassessment Report</h2>
                  <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">{report.target_skill_name}</p>
                </div>
                <ComparisonBadge status={report.overall_comparison_status} />
              </div>
              <p className="text-sm text-slate-700 dark:text-slate-300 leading-relaxed">{report.overall_summary}</p>
            </div>

            {/* Per-skill comparison cards */}
            {report.skills_evaluated.map((skill) => {
              const delta = skill.delta_knowledge_estimate;
              const deltaColor = delta !== null && delta > 0 ? "text-emerald-600 dark:text-emerald-400" : delta !== null && delta < 0 ? "text-rose-600 dark:text-rose-400" : "text-slate-700 dark:text-slate-300";
              return (
                <div key={`cmp-${skill.skill_id}`} className="bg-white dark:bg-[#13141a] rounded-2xl border border-slate-200 dark:border-white/5 shadow-sm p-6 space-y-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-bold text-slate-900 dark:text-white">{skill.skill_name}</span>
                    <ComparisonBadge status={skill.comparison_status} />
                  </div>

                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 text-center">
                    {[
                      { label: "Pre-Assessment", value: skill.baseline_estimate !== null ? `${Math.round(skill.baseline_estimate * 100)}%` : "—", sub: skill.baseline_uncertainty !== null ? `± ${(skill.baseline_uncertainty * 100).toFixed(1)}%` : "No data" },
                      { label: "Post-Assessment", value: skill.post_estimate !== null ? `${Math.round(skill.post_estimate * 100)}%` : "—", sub: skill.post_uncertainty !== null ? `± ${(skill.post_uncertainty * 100).toFixed(1)}%` : "No estimate" },
                      { label: "Delta (ΔK)", value: delta !== null ? `${delta > 0 ? "+" : ""}${(delta * 100).toFixed(1)}%` : "—", sub: "Posterior Mean Shift", highlight: true, highlightColor: deltaColor },
                      { label: "Reassessment", value: `${skill.reassessment_correct}/${skill.reassessment_questions}`, sub: `${skill.reassessment_incorrect} incorrect` },
                    ].map((s) => (
                      <div key={s.label} className="bg-slate-50 dark:bg-white/5 rounded-xl p-3 space-y-0.5">
                        <p className="text-xs text-slate-500 dark:text-slate-400">{s.label}</p>
                        <p className={`text-xl font-bold ${s.highlight ? s.highlightColor : "text-slate-900 dark:text-white"}`}>{s.value}</p>
                        <p className="text-[11px] text-slate-400 dark:text-slate-500">{s.sub}</p>
                      </div>
                    ))}
                  </div>

                  <p className="text-xs text-slate-600 dark:text-slate-400 leading-relaxed bg-slate-50 dark:bg-white/5 p-3 rounded-lg border border-slate-100 dark:border-white/5">
                    💡 {skill.interpretation}
                  </p>
                </div>
              );
            })}

            {/* Disclaimer */}
            <div className="rounded-2xl border border-slate-200 dark:border-white/5 bg-slate-50 dark:bg-white/5 p-5 text-xs text-slate-600 dark:text-slate-400 space-y-1">
              <h4 className="font-bold text-slate-800 dark:text-slate-200 uppercase tracking-wide">Methodology Notice</h4>
              <p className="leading-relaxed">{report.methodology_disclaimer}</p>
            </div>

            <button
              onClick={() => { setReport(null); setActiveAttempt(null); }}
              className="px-5 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white font-bold text-sm transition-colors"
            >
              Start New Reassessment
            </button>
          </div>
        )}

        {/* History */}
        {history.length > 0 && (
          <div className="bg-white dark:bg-[#13141a] rounded-2xl border border-slate-200 dark:border-white/5 shadow-sm p-6 space-y-4">
            <h3 className="font-bold text-slate-900 dark:text-white">Reassessment History</h3>
            <div className="divide-y divide-slate-100 dark:divide-white/5">
              {history.map((h) => (
                <div key={`hist-${h.id}`} className="py-3.5 flex items-center justify-between flex-wrap gap-3">
                  <div>
                    <span className="font-bold text-sm text-slate-800 dark:text-slate-200">{h.target_skill_name} (Attempt #{h.attempt_number})</span>
                    <span className="text-xs text-slate-400 dark:text-slate-500 block mt-0.5">
                      Plan #{h.remediation_plan_id} · {h.total_questions} questions · {h.created_at ? new Date(h.created_at).toLocaleDateString() : ""}
                    </span>
                  </div>
                  <div className="flex items-center gap-3">
                    <ComparisonBadge status={h.overall_comparison_status} />
                    <button
                      onClick={() => handleOpenHistoricalReport(h.id)}
                      className="px-3 py-1.5 rounded-lg border border-slate-200 dark:border-white/10 text-slate-700 dark:text-slate-300 hover:bg-slate-50 dark:hover:bg-white/5 font-semibold text-xs transition-colors"
                    >
                      View Report →
                    </button>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </AppShell>
  );
}

export default function ReassessmentPage() {
  return (
    <Suspense fallback={
      <AppShell>
        <div className="flex items-center justify-center min-h-[60vh]">
          <p className="text-slate-500 dark:text-slate-400 animate-pulse">Loading Reassessment Engine…</p>
        </div>
      </AppShell>
    }>
      <ReassessmentContent />
    </Suspense>
  );
}
