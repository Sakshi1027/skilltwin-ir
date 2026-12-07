"use client";

import { useEffect, useState, useCallback } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { getDevUserId } from "../../../services/devSession";
import {
  getMockInterviewSession,
  submitMockInterviewAnswer,
  completeMockInterview,
  MockInterviewSession,
} from "../../../services/api";
import { AppShell } from "../../../components/layout/AppShell";

function formatSeconds(sec: number): string {
  const m = Math.floor(sec / 60);
  const s = sec % 60;
  return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
}

export default function MockInterviewSessionPage() {
  const params = useParams();
  const router = useRouter();
  const interviewId = Number(params.interviewId);

  const [session, setSession] = useState<MockInterviewSession | null>(null);
  const [currentIndex, setCurrentIndex] = useState<number>(0);
  const [answerDraft, setAnswerDraft] = useState<string>("");
  const [remainingSeconds, setRemainingSeconds] = useState<number>(0);

  const [loading, setLoading] = useState<boolean>(true);
  const [submitting, setSubmitting] = useState<boolean>(false);
  const [ending, setEnding] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  const loadSession = useCallback(async () => {
    const uid = getDevUserId();
    if (!uid) {
      router.push("/login");
      return;
    }
    try {
      const data = await getMockInterviewSession(interviewId, uid);
      if (data.status !== "IN_PROGRESS") {
        router.replace(`/mock-interview/${interviewId}/report`);
        return;
      }
      setSession(data);
      setRemainingSeconds(data.remaining_seconds);
      const firstUnsolved = data.questions.findIndex((q) => !q.is_submitted);
      if (firstUnsolved >= 0) {
        setCurrentIndex(firstUnsolved);
      }
      setLoading(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load mock interview");
      setLoading(false);
    }
  }, [interviewId, router]);

  useEffect(() => {
    if (!Number.isNaN(interviewId)) {
      loadSession();
    }
  }, [interviewId, loadSession]);

  useEffect(() => {
    if (!session || session.status !== "IN_PROGRESS") return;
    const timer = setInterval(() => {
      const diff = Math.max(0, Math.floor((new Date(session.expires_at).getTime() - Date.now()) / 1000));
      setRemainingSeconds(diff);
      if (diff <= 0) {
        clearInterval(timer);
        const uid = getDevUserId();
        if (uid) {
          completeMockInterview(interviewId, uid)
            .then(() => router.replace(`/mock-interview/${interviewId}/report`))
            .catch(() => router.replace(`/mock-interview/${interviewId}/report`));
        }
      }
    }, 1000);
    return () => clearInterval(timer);
  }, [session, interviewId, router]);

  const currentQ = session?.questions[currentIndex];

  useEffect(() => {
    if (currentQ?.is_submitted) {
      setAnswerDraft(currentQ.submitted_answer_text || "");
    } else {
      setAnswerDraft("");
    }
  }, [currentIndex, currentQ?.interview_question_id, currentQ?.is_submitted, currentQ?.submitted_answer_text]);

  const handleSubmitAnswer = async () => {
    const uid = getDevUserId();
    if (!uid || !session || !currentQ || currentQ.is_submitted || submitting) return;

    setSubmitting(true);
    setError(null);
    try {
      await submitMockInterviewAnswer(session.id, uid, {
        interview_question_id: currentQ.interview_question_id,
        answer_text: answerDraft,
        is_answered: answerDraft.trim().length > 0,
      });
      const updated = await getMockInterviewSession(session.id, uid);
      setSession(updated);
      if (updated.status !== "IN_PROGRESS") {
        router.replace(`/mock-interview/${session.id}/report`);
        return;
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to submit answer");
    } finally {
      setSubmitting(false);
    }
  };

  const handleEndInterview = async () => {
    const uid = getDevUserId();
    if (!uid || !session || ending) return;
    setEnding(true);
    try {
      await completeMockInterview(session.id, uid);
      router.push(`/mock-interview/${session.id}/report`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to end interview");
      setEnding(false);
    }
  };

  if (loading) {
    return (
      <AppShell>
        <div className="flex items-center justify-center min-h-[60vh] text-slate-500 dark:text-slate-400 animate-pulse">
          Loading interview session…
        </div>
      </AppShell>
    );
  }

  if (error && !session) {
    return (
      <AppShell>
        <div className="max-w-xl mx-auto mt-10 bg-white dark:bg-[#13141a] border border-rose-200 dark:border-rose-900/40 rounded-2xl p-6 text-center space-y-4">
          <p className="text-rose-700 dark:text-rose-300 font-semibold">{error}</p>
          <Link href="/mock-interview" className="text-sm font-semibold text-indigo-600 dark:text-indigo-400 hover:underline">
            ← Back to Mock Interview Setup
          </Link>
        </div>
      </AppShell>
    );
  }

  if (!session || !currentQ) return null;

  const progressPct = Math.round((session.answered_count / session.total_questions) * 100);

  return (
    <AppShell>
      <div className="max-w-4xl mx-auto space-y-6 animate-fade-in">
        {/* Session Bar */}
        <div className="bg-white dark:bg-[#13141a] rounded-2xl border border-slate-200 dark:border-white/5 p-5 shadow-sm flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-lg font-bold text-slate-900 dark:text-white">
              {session.role_name || "Technical"} Mock Interview
            </h1>
            <p className="text-xs text-slate-500 dark:text-slate-400 capitalize mt-0.5">
              {session.interview_type.replace("_", " ")} · {session.difficulty} · Question {currentIndex + 1} of {session.total_questions}
            </p>
          </div>

          <div className="flex items-center gap-3">
            <span
              className={`px-3.5 py-1.5 rounded-xl text-sm font-mono font-bold border ${
                remainingSeconds <= 120
                  ? "bg-rose-50 dark:bg-rose-900/30 text-rose-700 dark:text-rose-300 border-rose-200 dark:border-rose-800 animate-pulse"
                  : "bg-slate-100 dark:bg-white/5 text-slate-800 dark:text-slate-200 border-slate-200 dark:border-white/10"
              }`}
            >
              ⏱ {formatSeconds(remainingSeconds)}
            </span>

            <button
              onClick={handleEndInterview}
              disabled={ending}
              className="px-4 py-2 rounded-xl bg-rose-600 text-white text-xs font-bold hover:bg-rose-700 disabled:opacity-50 transition-colors"
            >
              {ending ? "Ending…" : "End Interview"}
            </button>
          </div>
        </div>

        {/* Progress & Navigator */}
        <div className="bg-white dark:bg-[#13141a] rounded-2xl border border-slate-200 dark:border-white/5 p-5 shadow-sm space-y-3">
          <div className="flex justify-between text-xs font-semibold text-slate-600 dark:text-slate-400">
            <span>Interview Progress: {session.answered_count} / {session.total_questions} submitted</span>
            <span>{progressPct}%</span>
          </div>
          <div className="w-full h-2 bg-slate-100 dark:bg-white/10 rounded-full overflow-hidden">
            <div className="h-full bg-indigo-600 transition-all duration-300" style={{ width: `${progressPct}%` }} />
          </div>
          <div className="flex flex-wrap gap-2 pt-1">
            {session.questions.map((q, idx) => (
              <button
                key={q.interview_question_id}
                onClick={() => setCurrentIndex(idx)}
                className={`w-9 h-9 rounded-xl text-xs font-bold border transition-colors ${
                  idx === currentIndex
                    ? "bg-indigo-600 text-white border-indigo-600 shadow-sm"
                    : q.is_submitted
                    ? "bg-emerald-50 dark:bg-emerald-900/30 text-emerald-700 dark:text-emerald-300 border-emerald-300 dark:border-emerald-800"
                    : "bg-slate-50 dark:bg-white/5 text-slate-600 dark:text-slate-400 border-slate-200 dark:border-white/10 hover:bg-slate-100 dark:hover:bg-white/10"
                }`}
              >
                {q.sequence_number}
              </button>
            ))}
          </div>
        </div>

        {error && (
          <div className="p-4 rounded-xl bg-rose-50 dark:bg-rose-900/20 border border-rose-200 dark:border-rose-900/40 text-rose-700 dark:text-rose-300 text-sm">
            {error}
          </div>
        )}

        {/* Question Card */}
        <div className="bg-white dark:bg-[#13141a] rounded-2xl border border-slate-200 dark:border-white/5 p-6 shadow-sm space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap gap-2">
              <span className="text-xs font-semibold px-2.5 py-1 rounded-lg bg-slate-100 dark:bg-white/10 text-slate-700 dark:text-slate-300 capitalize">
                {currentQ.difficulty}
              </span>
              <span
                className={`text-xs font-semibold px-2.5 py-1 rounded-lg ${
                  currentQ.question_type === "short_answer"
                    ? "bg-purple-50 dark:bg-purple-900/30 text-purple-700 dark:text-purple-300"
                    : "bg-sky-50 dark:bg-sky-900/30 text-sky-700 dark:text-sky-300"
                }`}
              >
                {currentQ.question_type === "short_answer" ? "Descriptive" : "Concept Prompt"}
              </span>
              {currentQ.skill_names.map((sn) => (
                <span key={sn} className="text-xs font-medium px-2.5 py-1 rounded-lg bg-indigo-50 dark:bg-indigo-900/30 text-indigo-700 dark:text-indigo-300">
                  {sn}
                </span>
              ))}
            </div>
            {currentQ.is_submitted && (
              <span className="text-xs font-bold px-3 py-1 rounded-full bg-emerald-50 dark:bg-emerald-900/30 text-emerald-700 dark:text-emerald-300 border border-emerald-200 dark:border-emerald-800">
                Submitted ({currentQ.evaluation_status})
              </span>
            )}
          </div>

          <h2 className="text-base sm:text-lg font-semibold text-slate-900 dark:text-white leading-relaxed">
            {currentQ.question_text}
          </h2>

          <textarea
            value={answerDraft}
            onChange={(e) => setAnswerDraft(e.target.value)}
            disabled={currentQ.is_submitted}
            rows={7}
            placeholder="Write a clear, structured technical explanation..."
            className="w-full rounded-xl border border-slate-200 dark:border-white/10 bg-slate-50 dark:bg-[#1a1b22] p-4 text-sm text-slate-900 dark:text-slate-100 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-indigo-500 disabled:opacity-60"
          />

          {currentQ.is_submitted && currentQ.feedback && (
            <div className="p-4 rounded-xl bg-slate-50 dark:bg-white/5 border border-slate-200 dark:border-white/10 text-xs space-y-2">
              <div className="flex items-center justify-between font-bold text-slate-800 dark:text-slate-200">
                <span>Evaluation: {currentQ.evaluation_status}</span>
                {currentQ.score !== null && <span>Score: {currentQ.score} / {currentQ.max_score}</span>}
              </div>
              {Array.isArray(currentQ.feedback.strengths) && currentQ.feedback.strengths.length > 0 && (
                <p className="text-emerald-700 dark:text-emerald-400">
                  <strong>Strengths:</strong> {(currentQ.feedback.strengths as string[]).join(" ")}
                </p>
              )}
              {Array.isArray(currentQ.feedback.improvement_suggestions) && currentQ.feedback.improvement_suggestions.length > 0 && (
                <p className="text-amber-700 dark:text-amber-400">
                  <strong>Suggestions:</strong> {(currentQ.feedback.improvement_suggestions as string[]).join(" ")}
                </p>
              )}
            </div>
          )}

          <div className="flex flex-wrap items-center justify-between gap-3 pt-2">
            <button
              type="button"
              onClick={() => setCurrentIndex((i) => Math.max(0, i - 1))}
              disabled={currentIndex === 0}
              className="px-4 py-2 rounded-xl border border-slate-200 dark:border-white/10 text-sm font-semibold text-slate-700 dark:text-slate-300 disabled:opacity-40 hover:bg-slate-50 dark:hover:bg-white/5"
            >
              ← Previous
            </button>

            <div className="flex items-center gap-3">
              {!currentQ.is_submitted && (
                <button
                  type="button"
                  onClick={handleSubmitAnswer}
                  disabled={submitting}
                  className="px-5 py-2.5 rounded-xl bg-indigo-600 text-white text-sm font-bold hover:bg-indigo-700 disabled:opacity-50 shadow-sm"
                >
                  {submitting ? "Evaluating…" : "Submit Answer"}
                </button>
              )}

              {currentIndex < session.questions.length - 1 ? (
                <button
                  type="button"
                  onClick={() => setCurrentIndex((i) => Math.min(session.questions.length - 1, i + 1))}
                  className="px-4 py-2.5 rounded-xl bg-slate-900 dark:bg-white text-white dark:text-slate-900 text-sm font-bold hover:bg-slate-800 dark:hover:bg-slate-100"
                >
                  Next Question →
                </button>
              ) : (
                <button
                  type="button"
                  onClick={handleEndInterview}
                  disabled={ending}
                  className="px-4 py-2.5 rounded-xl bg-emerald-600 text-white text-sm font-bold hover:bg-emerald-700"
                >
                  Finish &amp; View Report →
                </button>
              )}
            </div>
          </div>
        </div>
      </div>
    </AppShell>
  );
}
