"use client";

import { useState, useEffect, useMemo, useRef } from "react";
import { useRouter } from "next/navigation";
import { getDevUserId } from "../../services/devSession";
import {
  getSkills,
  Skill,
  startTimedPractice,
  getTimedPracticeSession,
  submitTimedPracticeResponse,
  completeTimedPractice,
  getTimedPracticeHistory,
  TimedPracticeSession,
  TimedPracticeHistoryItem,
  TimedPracticeReport,
  PracticeQuestion,
} from "../../services/api";
import { AppShell } from "../../components/layout/AppShell";
import { ProgressRing } from "../../components/ui/ProgressRing";

export default function TimedPracticePage() {
  const router = useRouter();

  const [skills, setSkills] = useState<Skill[]>([]);
  const [selectedSkillIds, setSelectedSkillIds] = useState<number[]>([]);
  const [difficulty, setDifficulty] = useState<string>("all");
  const [durationMinutes, setDurationMinutes] = useState<number>(20);
  const [totalQuestions, setTotalQuestions] = useState<number>(10);

  const [activeSession, setActiveSession] = useState<TimedPracticeSession | null>(null);
  const [currentIndex, setCurrentIndex] = useState<number>(0);
  const [selectedOption, setSelectedOption] = useState<string>("");
  const [remainingSeconds, setRemainingSeconds] = useState<number>(0);
  const [sessionExpired, setSessionExpired] = useState<boolean>(false);
  const [submitting, setSubmitting] = useState<boolean>(false);

  const questionStartTimeRef = useRef<number>(Date.now());
  const [questionElapsedMap, setQuestionElapsedMap] = useState<Record<number, number>>({});

  const [history, setHistory] = useState<TimedPracticeHistoryItem[]>([]);
  const [report, setReport] = useState<TimedPracticeReport | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const userId = getDevUserId();
    if (!userId) {
      router.replace("/onboarding");
      return;
    }

    Promise.all([
      getSkills().catch(() => []),
      getTimedPracticeHistory(userId).catch(() => []),
    ]).then(([skillList, histList]) => {
      setSkills(skillList);
      setHistory(histList);
      setLoading(false);
    });
  }, [router]);

  useEffect(() => {
    if (!activeSession || activeSession.status !== "IN_PROGRESS") return;

    const timer = setInterval(() => {
      const now = Date.now();
      const expiresAt = new Date(activeSession.expires_at).getTime();
      const diff = Math.max(0, Math.floor((expiresAt - now) / 1000));
      setRemainingSeconds(diff);

      if (diff <= 0) {
        setSessionExpired(true);
        clearInterval(timer);
        handleAutoExpire();
      }
    }, 1000);

    return () => clearInterval(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeSession]);

  const recordQuestionTime = () => {
    if (!activeSession) return;
    const currentQ = activeSession.questions[currentIndex];
    if (!currentQ) return;

    const now = Date.now();
    const elapsed = Math.floor((now - questionStartTimeRef.current) / 1000);
    setQuestionElapsedMap((prev) => ({
      ...prev,
      [currentQ.id]: (prev[currentQ.id] || 0) + Math.max(1, elapsed),
    }));
    questionStartTimeRef.current = now;
  };

  const handleAutoExpire = async () => {
    const userId = getDevUserId();
    if (!userId || !activeSession) return;
    try {
      const sid = activeSession.id;
      await completeTimedPractice(sid, userId);
      setActiveSession(null);
      setRemainingSeconds(0);
      router.push(`/timed-practice/${sid}/report`);
    } catch (err: unknown) {
      console.error("Auto expire error:", err);
    }
  };

  const handleStartSession = async () => {
    const userId = getDevUserId();
    if (!userId) return;

    setError(null);
    setLoading(true);
    try {
      const session = await startTimedPractice(userId, {
        duration_minutes: durationMinutes,
        total_questions: totalQuestions,
        skill_ids: selectedSkillIds.length > 0 ? selectedSkillIds : undefined,
        difficulty: difficulty === "all" ? undefined : difficulty,
      });
      setActiveSession(session);
      setCurrentIndex(0);
      setSelectedOption("");
      setReport(null);
      setSessionExpired(false);
      setQuestionElapsedMap({});
      questionStartTimeRef.current = Date.now();

      const expiresAt = new Date(session.expires_at).getTime();
      setRemainingSeconds(Math.max(0, Math.floor((expiresAt - Date.now()) / 1000)));
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to start timed practice");
    } finally {
      setLoading(false);
    }
  };

  const handleSubmitAnswer = async (skip: boolean = false) => {
    const userId = getDevUserId();
    if (!userId || !activeSession || submitting) return;

    const currentQ = activeSession.questions[currentIndex];
    if (!currentQ) return;

    recordQuestionTime();
    const timeSpent = questionElapsedMap[currentQ.id] || 5;

    setSubmitting(true);
    try {
      await submitTimedPracticeResponse(activeSession.id, userId, {
        question_id: currentQ.id,
        answer_text: skip ? null : selectedOption,
        time_spent_seconds: timeSpent,
        is_answered: !skip,
      });

      const updated = await getTimedPracticeSession(activeSession.id, userId);
      setActiveSession(updated);

      if (updated.status !== "IN_PROGRESS") {
        setSessionExpired(true);
        const sid = activeSession.id;
        setActiveSession(null);
        setRemainingSeconds(0);
        router.push(`/timed-practice/${sid}/report`);
        return;
      }

      if (currentIndex < updated.questions.length - 1) {
        setCurrentIndex(currentIndex + 1);
        setSelectedOption("");
        questionStartTimeRef.current = Date.now();
      } else {
        const sid = activeSession.id;
        await completeTimedPractice(sid, userId);
        setActiveSession(null);
        setRemainingSeconds(0);
        router.push(`/timed-practice/${sid}/report`);
      }
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : "Failed to submit response";
      if (msg.includes("EXPIRED") || msg.includes("Cannot submit response")) {
        setSessionExpired(true);
        const sid = activeSession.id;
        await completeTimedPractice(sid, userId).catch(() => null);
        setActiveSession(null);
        setRemainingSeconds(0);
        router.push(`/timed-practice/${sid}/report`);
      } else {
        setError(msg);
      }
    } finally {
      setSubmitting(false);
    }
  };

  const handleFinalizeSession = async () => {
    const userId = getDevUserId();
    if (!userId || !activeSession) return;

    if (!confirm("Are you sure you want to finalize and submit this timed session?")) return;

    recordQuestionTime();
    setLoading(true);
    try {
      const sid = activeSession.id;
      await completeTimedPractice(sid, userId);
      setActiveSession(null);
      setRemainingSeconds(0);
      router.push(`/timed-practice/${sid}/report`);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to complete timed practice");
    } finally {
      setLoading(false);
    }
  };

  const handleViewHistoricalReport = (sessionId: number) => {
    router.push(`/timed-practice/${sessionId}/report`);
  };

  const formatTime = (secs: number) => {
    const m = Math.floor(secs / 60);
    const s = secs % 60;
    return `${m.toString().padStart(2, "0")}:${s.toString().padStart(2, "0")}`;
  };

  const currentQ: PracticeQuestion | undefined = activeSession?.questions[currentIndex];
  const answeredIds = useMemo(() => {
    if (!activeSession) return new Set<number>();
    return new Set(
      Object.keys(activeSession.question_timing_data || {})
        .filter((k) => activeSession.question_timing_data[k].is_answered)
        .map(Number)
    );
  }, [activeSession]);

  const totalSessionSecs = (activeSession?.total_duration_seconds ?? durationMinutes * 60) || 1;
  const timePct = Math.min(100, Math.max(0, Math.round((remainingSeconds / totalSessionSecs) * 100)));

  return (
    <AppShell>
      <div className="space-y-6 animate-fade-in">
        {/* Header */}
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold text-slate-900 dark:text-white">Timed Practice</h1>
            <p className="text-sm text-slate-500 dark:text-slate-400 mt-0.5">
              Server-enforced countdown sessions with response-speed analytics
            </p>
          </div>
        </div>

        {error && (
          <div className="rounded-xl border border-rose-200 dark:border-rose-900/40 bg-rose-50 dark:bg-rose-900/20 p-4 text-sm text-rose-700 dark:text-rose-300 flex items-center justify-between">
            <span>⚠️ {error}</span>
            <button onClick={() => setError(null)} className="font-bold ml-4">✕</button>
          </div>
        )}

        {/* 1. SETUP */}
        {!activeSession && !report && (
          <div className="bg-white dark:bg-[#13141a] rounded-2xl border border-slate-200 dark:border-white/5 p-6 shadow-sm space-y-6">
            <h2 className="text-lg font-bold text-slate-900 dark:text-white">Configure Timed Session</h2>

            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-5">
              <div>
                <label className="block text-xs font-bold text-slate-500 dark:text-slate-400 uppercase tracking-wide mb-2">
                  Session Duration
                </label>
                <div className="grid grid-cols-2 gap-2">
                  {[10, 20, 30, 45].map((mins) => (
                    <button
                      key={`dur-${mins}`}
                      onClick={() => setDurationMinutes(mins)}
                      className={`py-2 px-3 text-xs font-bold rounded-xl border transition-all ${
                        durationMinutes === mins
                          ? "bg-indigo-600 text-white border-indigo-600 shadow-sm"
                          : "bg-slate-50 dark:bg-white/5 text-slate-700 dark:text-slate-300 border-slate-200 dark:border-white/10 hover:border-indigo-300 dark:hover:border-indigo-700"
                      }`}
                    >
                      ⏱ {mins}m
                    </button>
                  ))}
                </div>
              </div>

              <div>
                <label className="block text-xs font-bold text-slate-500 dark:text-slate-400 uppercase tracking-wide mb-2">
                  Question Count
                </label>
                <div className="grid grid-cols-3 gap-2">
                  {[5, 10, 15].map((cnt) => (
                    <button
                      key={`cnt-${cnt}`}
                      onClick={() => setTotalQuestions(cnt)}
                      className={`py-2 px-3 text-xs font-bold rounded-xl border transition-all ${
                        totalQuestions === cnt
                          ? "bg-indigo-600 text-white border-indigo-600 shadow-sm"
                          : "bg-slate-50 dark:bg-white/5 text-slate-700 dark:text-slate-300 border-slate-200 dark:border-white/10 hover:border-indigo-300 dark:hover:border-indigo-700"
                      }`}
                    >
                      {cnt} Qs
                    </button>
                  ))}
                </div>
              </div>

              <div>
                <label className="block text-xs font-bold text-slate-500 dark:text-slate-400 uppercase tracking-wide mb-2">
                  Difficulty
                </label>
                <select
                  value={difficulty}
                  onChange={(e) => setDifficulty(e.target.value)}
                  className="w-full text-sm font-medium bg-white dark:bg-[#1a1b22] border border-slate-200 dark:border-white/10 rounded-xl px-3 py-2.5 text-slate-800 dark:text-slate-200 focus:outline-none focus:ring-2 focus:ring-indigo-500"
                >
                  <option value="all">Mixed (All)</option>
                  <option value="easy">Easy Only</option>
                  <option value="medium">Medium Only</option>
                  <option value="hard">Hard Only</option>
                </select>
              </div>

              <div>
                <label className="block text-xs font-bold text-slate-500 dark:text-slate-400 uppercase tracking-wide mb-2">
                  Target Skill (Optional)
                </label>
                <select
                  value={selectedSkillIds[0] || ""}
                  onChange={(e) => {
                    const val = e.target.value;
                    setSelectedSkillIds(val ? [Number(val)] : []);
                  }}
                  className="w-full text-sm font-medium bg-white dark:bg-[#1a1b22] border border-slate-200 dark:border-white/10 rounded-xl px-3 py-2.5 text-slate-800 dark:text-slate-200 focus:outline-none focus:ring-2 focus:ring-indigo-500"
                >
                  <option value="">All Skills</option>
                  {skills.map((s) => (
                    <option key={`sk-${s.id}`} value={s.id}>
                      {s.name} ({s.category || "DSA"})
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div className="pt-4 border-t border-slate-100 dark:border-white/5 flex items-center justify-between flex-wrap gap-4">
              <span className="text-xs text-slate-500 dark:text-slate-400">
                ⚡ Server-enforced timestamps prevent timer drift on reload.
              </span>
              <button
                onClick={handleStartSession}
                disabled={loading}
                className="py-3 px-7 bg-indigo-600 hover:bg-indigo-700 disabled:opacity-40 text-white font-bold text-sm rounded-xl shadow-lg shadow-indigo-500/20 transition-all"
              >
                {loading ? "Starting…" : "Begin Timed Session →"}
              </button>
            </div>
          </div>
        )}

        {/* 2. ACTIVE TIMED SESSION */}
        {activeSession && !sessionExpired && currentQ && (
          <div className="bg-white dark:bg-[#13141a] rounded-2xl border border-slate-200 dark:border-white/5 p-6 shadow-sm space-y-6">
            {/* Timer + Progress */}
            <div className="flex items-center justify-between flex-wrap gap-4 pb-4 border-b border-slate-100 dark:border-white/5">
              <div>
                <span className="text-xs font-bold uppercase tracking-wider text-slate-400 dark:text-slate-500">
                  Timed Session #{activeSession.id}
                </span>
                <h2 className="text-lg font-bold text-slate-900 dark:text-white mt-0.5">
                  Question {currentIndex + 1} of {activeSession.questions.length}
                </h2>
              </div>

              <div className="flex items-center gap-3">
                <ProgressRing
                  value={timePct}
                  size={52}
                  strokeWidth={5}
                  colorClass={remainingSeconds <= 120 ? "text-rose-500" : remainingSeconds <= 300 ? "text-amber-500" : "text-indigo-500"}
                />
                <div
                  className={`px-4 py-2 rounded-xl border font-mono font-bold text-lg ${
                    remainingSeconds <= 120
                      ? "bg-rose-50 dark:bg-rose-900/30 text-rose-700 dark:text-rose-300 border-rose-300 dark:border-rose-800 animate-pulse"
                      : remainingSeconds <= 300
                      ? "bg-amber-50 dark:bg-amber-900/30 text-amber-700 dark:text-amber-300 border-amber-300 dark:border-amber-800"
                      : "bg-slate-50 dark:bg-white/5 text-slate-900 dark:text-white border-slate-200 dark:border-white/10"
                  }`}
                >
                  {formatTime(remainingSeconds)}
                </div>
              </div>
            </div>

            {/* Question Navigator */}
            <div className="flex items-center gap-2 flex-wrap">
              {activeSession.questions.map((q, idx) => {
                const isCurrent = idx === currentIndex;
                const isAnswered = answeredIds.has(q.id);
                return (
                  <button
                    key={`q-btn-${q.id}`}
                    onClick={() => {
                      recordQuestionTime();
                      setCurrentIndex(idx);
                      setSelectedOption("");
                    }}
                    className={`w-9 h-9 rounded-xl text-xs font-bold transition-all border ${
                      isCurrent
                        ? "bg-indigo-600 text-white border-indigo-600 ring-2 ring-indigo-500/30"
                        : isAnswered
                        ? "bg-emerald-50 dark:bg-emerald-900/30 text-emerald-700 dark:text-emerald-300 border-emerald-300 dark:border-emerald-800"
                        : "bg-slate-50 dark:bg-white/5 text-slate-600 dark:text-slate-400 border-slate-200 dark:border-white/10 hover:bg-slate-100 dark:hover:bg-white/10"
                    }`}
                  >
                    {idx + 1}
                  </button>
                );
              })}
            </div>

            {/* Question Content */}
            <div className="space-y-4">
              <div className="flex items-center gap-2">
                <span className="text-xs font-bold px-2.5 py-0.5 rounded-full bg-slate-100 dark:bg-white/10 text-slate-700 dark:text-slate-300 uppercase">
                  {currentQ.difficulty}
                </span>
                <span className="text-xs font-bold px-2.5 py-0.5 rounded-full bg-indigo-50 dark:bg-indigo-900/30 text-indigo-700 dark:text-indigo-300 uppercase">
                  {currentQ.question_type}
                </span>
              </div>
              <p className="text-base font-semibold text-slate-900 dark:text-white leading-relaxed">
                {currentQ.question_text}
              </p>

              {currentQ.options && currentQ.options.length > 0 ? (
                <div className="space-y-2.5 pt-2">
                  {currentQ.options.map((opt: string, oIdx: number) => (
                    <label
                      key={`opt-${oIdx}`}
                      className={`flex items-center gap-3 p-3.5 rounded-xl border text-sm font-medium cursor-pointer transition-all ${
                        selectedOption === opt
                          ? "bg-indigo-50 dark:bg-indigo-900/30 border-indigo-500 text-indigo-800 dark:text-indigo-200 ring-1 ring-indigo-500"
                          : "bg-slate-50 dark:bg-white/5 border-slate-200 dark:border-white/10 text-slate-700 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-white/10"
                      }`}
                    >
                      <input
                        type="radio"
                        name="timed-option"
                        value={opt}
                        checked={selectedOption === opt}
                        onChange={(e) => setSelectedOption(e.target.value)}
                        className="text-indigo-600 focus:ring-indigo-500 w-4 h-4"
                      />
                      <span>{opt}</span>
                    </label>
                  ))}
                </div>
              ) : (
                <textarea
                  rows={3}
                  value={selectedOption}
                  onChange={(e) => setSelectedOption(e.target.value)}
                  placeholder="Enter your technical answer here..."
                  className="w-full text-sm p-3.5 border border-slate-200 dark:border-white/10 bg-white dark:bg-[#1a1b22] rounded-xl focus:outline-none focus:ring-2 focus:ring-indigo-500 text-slate-900 dark:text-slate-100"
                />
              )}
            </div>

            {/* Footer actions */}
            <div className="pt-4 border-t border-slate-100 dark:border-white/5 flex items-center justify-between flex-wrap gap-3">
              <div className="flex items-center gap-2">
                <button
                  onClick={() => handleSubmitAnswer(true)}
                  disabled={submitting}
                  className="py-2.5 px-4 rounded-xl border border-slate-200 dark:border-white/10 hover:bg-slate-50 dark:hover:bg-white/5 text-xs font-bold text-slate-600 dark:text-slate-400 transition-colors"
                >
                  Skip Question
                </button>
                <button
                  onClick={handleFinalizeSession}
                  className="py-2.5 px-4 rounded-xl border border-rose-200 dark:border-rose-900/40 hover:bg-rose-50 dark:hover:bg-rose-900/20 text-xs font-bold text-rose-600 dark:text-rose-400 transition-colors"
                >
                  End &amp; Submit Session
                </button>
              </div>

              <button
                onClick={() => handleSubmitAnswer(false)}
                disabled={submitting || !selectedOption}
                className="py-2.5 px-6 rounded-xl bg-indigo-600 hover:bg-indigo-700 disabled:opacity-40 text-white font-bold text-xs shadow-sm transition-all"
              >
                {submitting ? "Submitting…" : currentIndex === activeSession.questions.length - 1 ? "Save & Finish →" : "Save & Next →"}
              </button>
            </div>
          </div>
        )}

        {/* 3. REPORT */}
        {report && (
          <div className="bg-white dark:bg-[#13141a] rounded-2xl border border-slate-200 dark:border-white/5 p-6 shadow-sm space-y-6">
            <div className="flex items-center justify-between flex-wrap gap-4 pb-4 border-b border-slate-100 dark:border-white/5">
              <div>
                <span className="text-xs font-bold uppercase tracking-wider text-slate-400 dark:text-slate-500">
                  Performance Report · Session #{report.session_id}
                </span>
                <h2 className="text-xl font-bold text-slate-900 dark:text-white mt-0.5">
                  Timed Practice Analytics
                </h2>
              </div>
              <button
                onClick={() => setReport(null)}
                className="py-2 px-4 rounded-xl border border-slate-200 dark:border-white/10 hover:bg-slate-50 dark:hover:bg-white/5 text-xs font-bold text-slate-700 dark:text-slate-300"
              >
                ← Back to Setup
              </button>
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
              <div className="p-4 rounded-xl border border-slate-200 dark:border-white/10 bg-slate-50 dark:bg-white/5">
                <span className="text-xs font-bold text-slate-500 dark:text-slate-400 uppercase">Accuracy</span>
                <p className="text-2xl font-bold text-indigo-600 dark:text-indigo-400 mt-1">{report.accuracy_percentage}%</p>
                <span className="text-[11px] text-slate-400">{report.correct_count} / {report.questions_attempted} correct</span>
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

            {report.per_skill_performance.length > 0 && (
              <div className="space-y-3">
                <h3 className="text-sm font-bold text-slate-900 dark:text-white uppercase tracking-wide">Skill Breakdown</h3>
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

            <div className="p-4 rounded-xl bg-amber-50 dark:bg-amber-900/15 border border-amber-200 dark:border-amber-900/40 text-xs text-amber-800 dark:text-amber-400 leading-relaxed">
              <strong>Methodology Note:</strong> {report.methodology_disclaimer}
            </div>
          </div>
        )}

        {/* 4. HISTORY */}
        {history.length > 0 && !activeSession && (
          <div className="bg-white dark:bg-[#13141a] rounded-2xl border border-slate-200 dark:border-white/5 p-6 shadow-sm space-y-4">
            <h3 className="font-bold text-slate-900 dark:text-white">Past Timed Practice Sessions</h3>
            <div className="divide-y divide-slate-100 dark:divide-white/5">
              {history.map((h) => (
                <div key={`hist-${h.id}`} className="py-3.5 flex items-center justify-between flex-wrap gap-4">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="font-bold text-slate-900 dark:text-white text-sm">Session #{h.id}</span>
                      <span className={`text-[10px] font-bold px-2 py-0.5 rounded-full ${
                        h.status === "COMPLETED"
                          ? "bg-emerald-100 dark:bg-emerald-900/30 text-emerald-800 dark:text-emerald-300"
                          : "bg-amber-100 dark:bg-amber-900/30 text-amber-800 dark:text-amber-300"
                      }`}>
                        {h.status}
                      </span>
                    </div>
                    <span className="text-xs text-slate-400 dark:text-slate-500 mt-0.5 block">
                      {new Date(h.started_at).toLocaleDateString()} · {formatTime(h.total_duration_seconds)} max · {h.total_questions} questions
                    </span>
                  </div>

                  <div className="flex items-center gap-4">
                    <div className="text-right">
                      <span className="text-sm font-bold text-slate-900 dark:text-white">{h.accuracy_percentage}%</span>
                      <span className="text-[11px] text-slate-400 block">{h.correct_count} correct</span>
                    </div>
                    <button
                      onClick={() => handleViewHistoricalReport(h.id)}
                      className="py-1.5 px-3 rounded-xl border border-slate-200 dark:border-white/10 hover:bg-slate-50 dark:hover:bg-white/5 text-xs font-semibold text-slate-700 dark:text-slate-300"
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
