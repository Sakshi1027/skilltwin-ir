"use client";

import { useState, useEffect } from "react";
import { useRouter } from "next/navigation";
import { getDevUserId } from "../../services/devSession";
import {
  startDiagnostic,
  storeResponse,
  completePracticeSession,
  getDiagnosticResults,
  DiagnosticStartResponse,
  DiagnosticResultSummary,
} from "../../services/api";
import { AppShell } from "../../components/layout/AppShell";

export default function DiagnosticPage() {
  const router = useRouter();

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [session, setSession] = useState<DiagnosticStartResponse | null>(null);
  const [currentIndex, setCurrentIndex] = useState(0);
  const [selectedOption, setSelectedOption] = useState<string | null>(null);
  const [startTime, setStartTime] = useState<number>(0);

  const [results, setResults] = useState<DiagnosticResultSummary | null>(null);

  useEffect(() => {
    const userId = getDevUserId();
    if (!userId) {
      router.replace("/onboarding");
      return;
    }

    startDiagnostic(userId)
      .then((res) => {
        setSession(res);
        setStartTime(Date.now());
        setLoading(false);
      })
      .catch((err) => {
        setError(err.message);
        setLoading(false);
      });
  }, [router]);

  const handleNext = async (explicitOption?: string) => {
    const finalOption = explicitOption !== undefined ? explicitOption : selectedOption;
    if (!session || finalOption === null) return;
    const currentQ = session.questions[currentIndex];
    const timeSpent = Math.floor((Date.now() - startTime) / 1000);

    try {
      await storeResponse(session.assessment_session.id, {
        question_id: currentQ.id,
        is_correct: false,
        answer_text: finalOption,
        response_time_seconds: timeSpent,
      });

      setSelectedOption(null);
      setStartTime(Date.now());

      if (currentIndex < session.questions.length - 1) {
        setCurrentIndex((c) => c + 1);
      } else {
        await completePracticeSession(session.assessment_session.id);
        const resultSum = await getDiagnosticResults(session.assessment_session.id);
        setResults(resultSum);
      }
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "An error occurred");
    }
  };

  if (loading) {
    return (
      <AppShell>
        <div className="flex items-center justify-center min-h-[60vh]">
          <div className="text-center space-y-4">
            <div className="w-16 h-16 rounded-full bg-indigo-100 dark:bg-indigo-900/30 flex items-center justify-center mx-auto animate-pulse">
              <svg className="w-8 h-8 text-indigo-600" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9.663 17h4.673M12 3v1m6.364 1.636l-.707.707M21 12h-1M4 12H3m3.343-5.657l-.707-.707m2.828 9.9a5 5 0 117.072 0l-.548.547A3.374 3.374 0 0014 18.469V19a2 2 0 11-4 0v-.531c0-.895-.356-1.754-.988-2.386l-.548-.547z" />
              </svg>
            </div>
            <p className="text-slate-600 dark:text-slate-400 font-medium">Starting Diagnostic Assessment…</p>
          </div>
        </div>
      </AppShell>
    );
  }

  if (error) {
    return (
      <AppShell>
        <div className="flex items-center justify-center min-h-[60vh]">
          <div className="bg-white dark:bg-[#13141a] rounded-2xl border border-rose-200 dark:border-rose-900/50 p-8 max-w-md text-center shadow-sm space-y-4">
            <div className="w-12 h-12 rounded-full bg-rose-100 dark:bg-rose-900/30 flex items-center justify-center mx-auto text-rose-600 font-bold text-xl">!</div>
            <h2 className="text-lg font-bold text-slate-900 dark:text-white">Assessment Error</h2>
            <p className="text-sm text-slate-600 dark:text-slate-400">{error}</p>
            <button onClick={() => router.push("/dashboard")} className="px-6 py-2.5 bg-indigo-600 hover:bg-indigo-700 text-white rounded-xl font-semibold text-sm transition-colors">
              Back to Dashboard
            </button>
          </div>
        </div>
      </AppShell>
    );
  }

  if (!session) return null;

  if (!results && session.questions.length === 0) {
    return (
      <AppShell>
        <div className="flex items-center justify-center min-h-[60vh]">
          <div className="bg-white dark:bg-[#13141a] border border-slate-200 dark:border-white/5 rounded-2xl p-8 max-w-md text-center shadow-sm space-y-4">
            <div className="text-4xl">🧪</div>
            <h1 className="text-xl font-bold text-slate-900 dark:text-white">No Questions Available</h1>
            <p className="text-sm text-slate-600 dark:text-slate-400">
              No diagnostic questions are currently available for your profile. Complete your profile or target role setup and try again.
            </p>
            <button onClick={() => router.push("/dashboard")} className="px-6 py-2.5 bg-indigo-600 hover:bg-indigo-700 text-white rounded-xl font-semibold text-sm transition-colors">
              Return to Dashboard
            </button>
          </div>
        </div>
      </AppShell>
    );
  }

  if (results) {
    const pct = Math.round(results.overall_accuracy);
    const color = pct >= 70 ? "emerald" : pct >= 50 ? "amber" : "rose";
    const colorMap = { emerald: "text-emerald-600", amber: "text-amber-600", rose: "text-rose-600" };
    const bgMap = { emerald: "bg-emerald-50 dark:bg-emerald-900/20 border-emerald-200 dark:border-emerald-900/40", amber: "bg-amber-50 dark:bg-amber-900/20 border-amber-200 dark:border-amber-900/40", rose: "bg-rose-50 dark:bg-rose-900/20 border-rose-200 dark:border-rose-900/40" };

    return (
      <AppShell>
        <div className="max-w-4xl mx-auto space-y-6 animate-fade-in">
          {/* Header */}
          <div className="text-center space-y-2">
            <div className="text-5xl">{pct >= 70 ? "🏆" : pct >= 50 ? "👍" : "💪"}</div>
            <h1 className="text-2xl font-bold text-slate-900 dark:text-white">Diagnostic Complete</h1>
            <p className="text-slate-500 dark:text-slate-400 text-sm">Your baseline performance has been recorded</p>
          </div>

          {/* Summary card */}
          <div className={`rounded-2xl border p-6 ${bgMap[color]}`}>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 text-center">
              {[
                { label: "Questions", value: results.total_questions, icon: "📝" },
                { label: "Correct", value: results.correct_count, icon: "✅" },
                { label: "Incorrect", value: results.incorrect_count, icon: "❌" },
                { label: "Accuracy", value: `${pct}%`, icon: "📊", highlight: true },
              ].map((s) => (
                <div key={s.label} className="space-y-1">
                  <div className="text-2xl">{s.icon}</div>
                  <div className={`text-2xl font-bold ${s.highlight ? colorMap[color] : "text-slate-900 dark:text-white"}`}>{s.value}</div>
                  <div className="text-xs text-slate-500 dark:text-slate-400">{s.label}</div>
                </div>
              ))}
            </div>
            <div className="mt-4 pt-4 border-t border-current/10 text-center text-xs text-slate-500 dark:text-slate-400">
              Total time: {results.total_time_seconds}s
            </div>
          </div>

          {/* Per-skill breakdown */}
          {Object.keys(results.performance_by_skill).length > 0 && (
            <div className="bg-white dark:bg-[#13141a] rounded-2xl border border-slate-200 dark:border-white/5 shadow-sm p-6 space-y-4">
              <h2 className="font-bold text-slate-900 dark:text-white">Performance by Skill</h2>
              <div className="space-y-3">
                {Object.entries(results.performance_by_skill).map(([skill, data]) => {
                  const acc = Math.round(data.accuracy);
                  const barColor = acc >= 70 ? "bg-emerald-500" : acc >= 50 ? "bg-amber-500" : "bg-rose-500";
                  return (
                    <div key={skill} className="space-y-1.5">
                      <div className="flex items-center justify-between text-sm">
                        <span className="font-medium text-slate-800 dark:text-slate-200">{skill}</span>
                        <span className="text-slate-500 dark:text-slate-400">{data.correct}/{data.total} · {acc}%</span>
                      </div>
                      <div className="h-2 rounded-full bg-slate-100 dark:bg-white/10 overflow-hidden">
                        <div className={`h-full rounded-full transition-all ${barColor}`} style={{ width: `${acc}%` }} />
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          <div className="flex gap-3">
            <button onClick={() => router.push("/skill-twin")} className="flex-1 py-3 rounded-xl bg-white dark:bg-white/5 border border-slate-200 dark:border-white/10 text-slate-700 dark:text-slate-300 hover:bg-slate-50 dark:hover:bg-white/10 font-semibold text-sm transition-colors">
              View Skill Twin →
            </button>
            <button onClick={() => router.push("/dashboard")} className="flex-1 py-3 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white font-semibold text-sm transition-colors">
              Back to Dashboard
            </button>
          </div>
        </div>
      </AppShell>
    );
  }

  const currentQ = session.questions[currentIndex];
  const progress = ((currentIndex) / session.total_questions) * 100;

  return (
    <AppShell fullBleed>
      <div className="max-w-4xl mx-auto px-4 py-8 space-y-6 animate-fade-in">
        {/* Progress header */}
        <div className="space-y-3">
          <div className="flex items-center justify-between">
            <div>
              <h1 className="text-lg font-bold text-slate-900 dark:text-white">Diagnostic Assessment</h1>
              <p className="text-sm text-slate-500 dark:text-slate-400">Establish your baseline knowledge</p>
            </div>
            <div className="text-right">
              <span className="text-2xl font-bold text-indigo-600">{currentIndex + 1}</span>
              <span className="text-slate-400 dark:text-slate-500 text-sm">/{session.total_questions}</span>
            </div>
          </div>
          {/* Progress bar */}
          <div className="h-2 rounded-full bg-slate-100 dark:bg-white/10 overflow-hidden">
            <div
              className="h-full rounded-full bg-indigo-600 transition-all duration-500"
              style={{ width: `${progress}%` }}
            />
          </div>
          <div className="flex gap-1">
            {session.questions.map((_, i) => (
              <div
                key={i}
                className={`flex-1 h-1 rounded-full transition-colors ${
                  i < currentIndex
                    ? "bg-indigo-500"
                    : i === currentIndex
                    ? "bg-indigo-300"
                    : "bg-slate-200 dark:bg-white/10"
                }`}
              />
            ))}
          </div>
        </div>

        {/* Question card */}
        <div className="bg-white dark:bg-[#13141a] rounded-2xl border border-slate-200 dark:border-white/5 shadow-sm p-6 space-y-6">
          {/* Difficulty badge */}
          <div className="flex items-center gap-2">
            <span className={`text-xs font-bold px-2.5 py-1 rounded-full uppercase tracking-wide ${
              currentQ.difficulty === "easy"
                ? "bg-emerald-50 dark:bg-emerald-900/30 text-emerald-700 dark:text-emerald-400"
                : currentQ.difficulty === "hard"
                ? "bg-rose-50 dark:bg-rose-900/30 text-rose-700 dark:text-rose-400"
                : "bg-amber-50 dark:bg-amber-900/30 text-amber-700 dark:text-amber-400"
            }`}>
              {currentQ.difficulty}
            </span>
          </div>

          <h2 className="text-lg font-semibold text-slate-900 dark:text-white leading-relaxed">
            {currentQ.question_text}
          </h2>

          {currentQ.options && currentQ.options.length > 0 ? (
            <div className="space-y-3">
              {currentQ.options.map((opt, idx) => (
                <button
                  key={idx}
                  onClick={() => setSelectedOption(opt)}
                  className={`w-full text-left p-4 rounded-xl border transition-all font-medium text-sm ${
                    selectedOption === opt
                      ? "bg-indigo-50 dark:bg-indigo-900/30 border-indigo-500 dark:border-indigo-500 text-indigo-700 dark:text-indigo-300 ring-1 ring-indigo-500"
                      : "bg-slate-50 dark:bg-white/5 border-slate-200 dark:border-white/10 text-slate-700 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-white/10 hover:border-slate-300 dark:hover:border-white/20"
                  }`}
                >
                  <span className="inline-flex items-center gap-3">
                    <span className={`w-6 h-6 rounded-full border-2 flex items-center justify-center text-xs font-bold flex-shrink-0 ${
                      selectedOption === opt
                        ? "border-indigo-500 bg-indigo-500 text-white"
                        : "border-slate-300 dark:border-white/20 text-slate-400"
                    }`}>
                      {String.fromCharCode(65 + idx)}
                    </span>
                    {opt}
                  </span>
                </button>
              ))}
            </div>
          ) : (
            <div>
              <textarea
                value={selectedOption ?? ""}
                onChange={(e) => setSelectedOption(e.target.value)}
                rows={4}
                placeholder="Type your answer here..."
                className="w-full p-4 rounded-xl border border-slate-200 dark:border-white/10 bg-slate-50 dark:bg-white/5 text-slate-900 dark:text-white text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
              />
            </div>
          )}
        </div>

        {/* Action buttons */}
        <div className="flex justify-between items-center">
          <button
            onClick={() => handleNext("")}
            className="px-5 py-2.5 rounded-xl text-slate-500 dark:text-slate-400 hover:text-slate-700 dark:hover:text-slate-200 hover:bg-slate-100 dark:hover:bg-white/5 font-medium text-sm transition-colors"
          >
            Skip →
          </button>
          <button
            onClick={() => handleNext()}
            disabled={!selectedOption}
            className={`px-8 py-3 rounded-xl font-bold text-sm transition-all ${
              selectedOption
                ? "bg-indigo-600 hover:bg-indigo-700 text-white shadow-lg shadow-indigo-500/20"
                : "bg-slate-100 dark:bg-white/5 text-slate-400 dark:text-slate-600 cursor-not-allowed"
            }`}
          >
            {currentIndex < session.questions.length - 1 ? "Next Question →" : "Submit Assessment →"}
          </button>
        </div>
      </div>
    </AppShell>
  );
}
