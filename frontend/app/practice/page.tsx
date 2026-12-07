"use client";

/**
 * app/practice/page.tsx — Practice Engine (Phase 5)
 *
 * Full student practice flow:
 *   1. Select Skill
 *   2. Select Difficulty
 *   3. Answer questions one by one
 *   4. Immediate feedback + explanation after submit
 *   5. Final accuracy summary
 *
 * NOTE: correct_answer is NEVER loaded before the student submits.
 *       It is only revealed in the feedback returned by /questions/{id}/evaluate.
 */

import { useEffect, useState, useRef } from "react";
import Link from "next/link";
import { getDevUserId } from "../../services/devSession";
import {
  getSkills,
  getQuestions,
  submitAnswer,
  createPracticeSession,
  completePracticeSession,
  storeResponse,
  type Skill,
  type PracticeQuestion,
  type AnswerFeedback,
  type AssessmentSession,
} from "../../services/api";
import { AppShell } from "../../components/layout/AppShell";

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------
type Stage = "setup" | "question" | "feedback" | "summary";

interface AttemptRecord {
  question: PracticeQuestion;
  selectedAnswer: string;
  feedback: AnswerFeedback;
  responseTimeSeconds: number;
}

const DIFFICULTIES = ["easy", "medium", "hard"] as const;
type Difficulty = (typeof DIFFICULTIES)[number];

const diffActiveStyle: Record<string, string> = {
  easy: "bg-emerald-50 dark:bg-emerald-950/40 border-emerald-500 text-emerald-700 dark:text-emerald-300 ring-1 ring-emerald-500",
  medium: "bg-amber-50 dark:bg-amber-950/40 border-amber-500 text-amber-700 dark:text-amber-300 ring-1 ring-amber-500",
  hard: "bg-rose-50 dark:bg-rose-950/40 border-rose-500 text-rose-700 dark:text-rose-300 ring-1 ring-rose-500",
};

const diffBadgeStyle: Record<string, string> = {
  easy: "bg-emerald-50 dark:bg-emerald-900/30 border-emerald-200 dark:border-emerald-800 text-emerald-700 dark:text-emerald-300",
  medium: "bg-amber-50 dark:bg-amber-900/30 border-amber-200 dark:border-amber-800 text-amber-700 dark:text-amber-300",
  hard: "bg-rose-50 dark:bg-rose-900/30 border-rose-200 dark:border-rose-800 text-rose-700 dark:text-rose-300",
};

const diffLabel: Record<string, string> = {
  easy: "🟢 Easy",
  medium: "🟡 Medium",
  hard: "🔴 Hard",
};

const catIcon: Record<string, string> = {
  Programming: "💻",
  DSA: "🧮",
  "Web Development": "🌐",
  "AI/ML": "🤖",
  Databases: "🗄️",
  "Operating Systems": "⚙️",
  "Computer Networks": "🔗",
  "Version Control": "📁",
  Cloud: "☁️",
  OOP: "🏗️",
};

function groupSkills(skills: Skill[]): Map<string, Skill[]> {
  const map = new Map<string, Skill[]>();
  for (const s of skills) {
    const cat = s.category ?? "Other";
    if (!map.has(cat)) map.set(cat, []);
    map.get(cat)!.push(s);
  }
  return map;
}

export default function PracticePage() {
  const [userId, setUserId] = useState<number | null>(null);

  const [skills, setSkills] = useState<Skill[]>([]);
  const [selectedSkill, setSelectedSkill] = useState<Skill | null>(null);
  const [selectedDifficulty, setSelectedDifficulty] = useState<Difficulty>("easy");
  const [loadingSetup, setLoadingSetup] = useState(false);
  const [setupError, setSetupError] = useState<string | null>(null);

  const [session, setSession] = useState<AssessmentSession | null>(null);
  const [questions, setQuestions] = useState<PracticeQuestion[]>([]);
  const [currentIndex, setCurrentIndex] = useState(0);
  const [stage, setStage] = useState<Stage>("setup");

  const [selectedOption, setSelectedOption] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [answerError, setAnswerError] = useState<string | null>(null);
  const [lastFeedback, setLastFeedback] = useState<AnswerFeedback | null>(null);
  const questionStartTime = useRef<number>(Date.now());

  const [attempts, setAttempts] = useState<AttemptRecord[]>([]);

  useEffect(() => {
    const id = getDevUserId();
    setUserId(id);
  }, []);

  useEffect(() => {
    getSkills()
      .then((list) => {
        setSkills(list);
        if (typeof window !== "undefined") {
          const sp = new URLSearchParams(window.location.search);
          const qSkill = sp.get("skill_id");
          if (qSkill) {
            const parsed = parseInt(qSkill, 10);
            const found = list.find((s) => s.id === parsed);
            if (found) setSelectedSkill(found);
          }
        }
      })
      .catch(() => setSkills([]));
  }, []);

  async function handleStartPractice() {
    if (!selectedSkill || !userId) return;
    setSetupError(null);
    setLoadingSetup(true);
    try {
      const qs = await getQuestions({
        skill_id: selectedSkill.id,
        difficulty: selectedDifficulty,
        question_type: "mcq",
        limit: 10,
      });

      if (qs.length === 0) {
        setSetupError(
          `No ${selectedDifficulty} questions found for ${selectedSkill.name}. Try a different difficulty.`
        );
        setLoadingSetup(false);
        return;
      }

      const shuffled = [...qs].sort(() => Math.random() - 0.5);
      const sess = await createPracticeSession(userId, shuffled.map((q) => q.id));

      setQuestions(shuffled);
      setSession(sess);
      setCurrentIndex(0);
      setAttempts([]);
      setSelectedOption(null);
      setAnswerError(null);
      setLastFeedback(null);
      setStage("question");
      questionStartTime.current = Date.now();
    } catch (err: unknown) {
      setSetupError(err instanceof Error ? err.message : "Failed to start practice. Is the backend running?");
    } finally {
      setLoadingSetup(false);
    }
  }

  async function handleSubmit() {
    if (!selectedOption || !session) return;
    const question = questions[currentIndex];
    const elapsed = Math.round((Date.now() - questionStartTime.current) / 1000);
    setSubmitting(true);
    setAnswerError(null);
    try {
      const feedback = await submitAnswer(question.id, selectedOption, elapsed);

      await storeResponse(session.id, {
        question_id: question.id,
        is_correct: feedback.is_correct,
        response_time_seconds: elapsed,
        answer_text: selectedOption,
      }).catch(() => {});

      setAttempts((prev) => [
        ...prev,
        {
          question,
          selectedAnswer: selectedOption,
          feedback,
          responseTimeSeconds: elapsed,
        },
      ]);

      setLastFeedback(feedback);
      setStage("feedback");
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : "Failed to submit answer. Please try again.";
      setAnswerError(msg);
      console.error("Submit error:", err);
    } finally {
      setSubmitting(false);
    }
  }

  function handleNext() {
    const nextIndex = currentIndex + 1;
    if (nextIndex >= questions.length) {
      if (session) {
        completePracticeSession(session.id).catch(() => {});
      }
      setStage("summary");
    } else {
      setCurrentIndex(nextIndex);
      setSelectedOption(null);
      setAnswerError(null);
      setLastFeedback(null);
      setStage("question");
      questionStartTime.current = Date.now();
    }
  }

  function handleRestart() {
    setStage("setup");
    setSelectedSkill(null);
    setSelectedDifficulty("easy");
    setQuestions([]);
    setSession(null);
    setAttempts([]);
    setCurrentIndex(0);
    setSelectedOption(null);
    setAnswerError(null);
    setLastFeedback(null);
  }

  if (!userId) {
    return (
      <AppShell>
        <div className="flex items-center justify-center min-h-[60vh]">
          <div className="bg-white dark:bg-[#13141a] rounded-2xl border border-slate-200 dark:border-white/5 p-8 text-center max-w-md space-y-4">
            <p className="text-slate-600 dark:text-slate-400 text-sm">
              Please sign in first to start practicing.
            </p>
            <Link
              href="/login"
              className="inline-block px-5 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-semibold transition-colors"
            >
              Go to Login
            </Link>
          </div>
        </div>
      </AppShell>
    );
  }

  const currentQ = questions[currentIndex];
  const correctCount = attempts.filter((a) => a.feedback.is_correct).length;
  const accuracy = attempts.length > 0 ? Math.round((correctCount / attempts.length) * 100) : 0;

  return (
    <AppShell>
      <div className="max-w-5xl mx-auto space-y-6 animate-fade-in">
        {/* Header */}
        <div className="flex items-center justify-between gap-4 flex-wrap">
          <div>
            <h1 className="text-2xl font-bold text-slate-900 dark:text-white">Practice Mode</h1>
            <p className="text-sm text-slate-500 dark:text-slate-400 mt-0.5">
              Sharpen specific skills with instant explanations and feedback
            </p>
          </div>
          {(stage === "question" || stage === "feedback") && (
            <div className="px-3.5 py-1.5 rounded-xl bg-indigo-50 dark:bg-indigo-950/50 border border-indigo-200 dark:border-indigo-800 text-xs font-bold text-indigo-700 dark:text-indigo-300">
              Question {currentIndex + 1} / {questions.length}
            </div>
          )}
        </div>

        {/* STAGE: SETUP */}
        {stage === "setup" && (
          <div className="space-y-6">
            {setupError && (
              <div className="px-4 py-3 rounded-xl bg-rose-50 dark:bg-rose-900/20 border border-rose-200 dark:border-rose-900/40 text-rose-700 dark:text-rose-300 text-sm">
                {setupError}
              </div>
            )}

            {/* Skill Selection */}
            <div className="bg-white dark:bg-[#13141a] border border-slate-200 dark:border-white/5 rounded-2xl p-6 shadow-sm space-y-4">
              <h2 className="font-bold text-slate-900 dark:text-white text-sm">
                1. Select a Skill
              </h2>
              {skills.length === 0 ? (
                <p className="text-slate-500 dark:text-slate-400 text-sm">
                  Loading skills… (make sure the backend is running and seeded)
                </p>
              ) : (
                <div className="space-y-4">
                  {Array.from(groupSkills(skills).entries()).map(([cat, catSkills]) => (
                    <div key={cat}>
                      <p className="text-xs font-semibold text-slate-500 dark:text-slate-400 mb-2">
                        {catIcon[cat] ?? "📚"} {cat}
                      </p>
                      <div className="flex flex-wrap gap-2">
                        {catSkills.map((s) => (
                          <button
                            key={s.id}
                            onClick={() => setSelectedSkill(s)}
                            className={`px-3.5 py-1.5 rounded-xl text-xs font-semibold border transition-all ${
                              selectedSkill?.id === s.id
                                ? "bg-indigo-600 border-indigo-600 text-white shadow-sm shadow-indigo-500/20"
                                : "bg-slate-50 dark:bg-white/5 border-slate-200 dark:border-white/10 text-slate-700 dark:text-slate-300 hover:border-indigo-300 dark:hover:border-indigo-700 hover:bg-indigo-50/50 dark:hover:bg-white/10"
                            }`}
                          >
                            {s.name}
                          </button>
                        ))}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>

            {/* Difficulty Selection */}
            <div className="bg-white dark:bg-[#13141a] border border-slate-200 dark:border-white/5 rounded-2xl p-6 shadow-sm space-y-4">
              <h2 className="font-bold text-slate-900 dark:text-white text-sm">
                2. Select Difficulty
              </h2>
              <div className="grid grid-cols-3 gap-3">
                {DIFFICULTIES.map((d) => (
                  <button
                    key={d}
                    onClick={() => setSelectedDifficulty(d)}
                    className={`py-3 rounded-xl text-sm font-bold border transition-all ${
                      selectedDifficulty === d
                        ? diffActiveStyle[d]
                        : "bg-slate-50 dark:bg-white/5 border-slate-200 dark:border-white/10 text-slate-600 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-white/10"
                    }`}
                  >
                    {diffLabel[d]}
                  </button>
                ))}
              </div>
            </div>

            {/* Start button */}
            <button
              onClick={handleStartPractice}
              disabled={!selectedSkill || loadingSetup}
              className="w-full py-3.5 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white font-bold transition-all disabled:opacity-40 disabled:cursor-not-allowed text-sm shadow-lg shadow-indigo-500/20"
            >
              {loadingSetup
                ? "Loading questions…"
                : selectedSkill
                ? `Start Practice — ${selectedSkill.name} · ${selectedDifficulty.charAt(0).toUpperCase() + selectedDifficulty.slice(1)}`
                : "Select a skill to start"}
            </button>
          </div>
        )}

        {/* STAGE: QUESTION */}
        {stage === "question" && currentQ && (
          <div className="space-y-5">
            <div>
              <div className="flex justify-between items-center text-xs text-slate-500 dark:text-slate-400 mb-2">
                <span className="font-semibold">
                  Question {currentIndex + 1} of {questions.length}
                </span>
                <span
                  className={`px-2.5 py-0.5 rounded-full text-xs font-bold border capitalize ${
                    diffBadgeStyle[currentQ.difficulty] ?? ""
                  }`}
                >
                  {currentQ.difficulty}
                </span>
              </div>
              <div className="h-2 bg-slate-100 dark:bg-white/10 rounded-full overflow-hidden">
                <div
                  className="h-full bg-indigo-600 rounded-full transition-all duration-300"
                  style={{ width: `${(currentIndex / questions.length) * 100}%` }}
                />
              </div>
            </div>

            <div className="bg-white dark:bg-[#13141a] border border-slate-200 dark:border-white/5 rounded-2xl p-6 shadow-sm space-y-5">
              <p className="text-base font-semibold text-slate-900 dark:text-white leading-relaxed">
                {currentQ.question_text}
              </p>

              {currentQ.options && (
                <div className="space-y-2.5">
                  {currentQ.options.map((opt, i) => (
                    <button
                      key={i}
                      onClick={() => setSelectedOption(opt)}
                      className={`w-full text-left p-4 rounded-xl border text-sm font-medium transition-all leading-relaxed ${
                        selectedOption === opt
                          ? "bg-indigo-50 dark:bg-indigo-900/30 border-indigo-500 text-indigo-700 dark:text-indigo-300 ring-1 ring-indigo-500"
                          : "bg-slate-50 dark:bg-white/5 border-slate-200 dark:border-white/10 text-slate-700 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-white/10"
                      }`}
                    >
                      <span className="inline-flex items-center gap-3">
                        <span
                          className={`w-6 h-6 rounded-full border-2 flex items-center justify-center text-xs font-bold flex-shrink-0 ${
                            selectedOption === opt
                              ? "border-indigo-500 bg-indigo-500 text-white"
                              : "border-slate-300 dark:border-white/20 text-slate-400"
                          }`}
                        >
                          {String.fromCharCode(65 + i)}
                        </span>
                        <span>{opt}</span>
                      </span>
                    </button>
                  ))}
                </div>
              )}
            </div>

            {answerError && (
              <div className="px-4 py-3 rounded-xl bg-rose-50 dark:bg-rose-900/20 border border-rose-200 dark:border-rose-900/40 text-rose-700 dark:text-rose-300 text-sm">
                {answerError}
              </div>
            )}

            <button
              onClick={handleSubmit}
              disabled={!selectedOption || submitting}
              className="w-full py-3.5 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white font-bold text-sm transition-all disabled:opacity-40 disabled:cursor-not-allowed shadow-lg shadow-indigo-500/20"
            >
              {submitting ? "Checking…" : "Submit Answer"}
            </button>
          </div>
        )}

        {/* STAGE: FEEDBACK */}
        {stage === "feedback" && currentQ && lastFeedback && (
          <div className="space-y-5">
            <div
              className={`rounded-2xl p-6 border ${
                lastFeedback.is_correct
                  ? "bg-emerald-50 dark:bg-emerald-900/20 border-emerald-200 dark:border-emerald-900/40"
                  : "bg-rose-50 dark:bg-rose-900/20 border-rose-200 dark:border-rose-900/40"
              }`}
            >
              <div className="flex items-center gap-3 mb-1">
                <span className="text-2xl">{lastFeedback.is_correct ? "✅" : "❌"}</span>
                <span
                  className={`font-bold text-lg ${
                    lastFeedback.is_correct
                      ? "text-emerald-700 dark:text-emerald-400"
                      : "text-rose-700 dark:text-rose-400"
                  }`}
                >
                  {lastFeedback.is_correct ? "Correct!" : "Incorrect"}
                </span>
              </div>
              {!lastFeedback.is_correct && lastFeedback.correct_answer && (
                <p className="text-sm text-slate-600 dark:text-slate-300">
                  Correct answer: <strong className="text-slate-900 dark:text-white">{lastFeedback.correct_answer}</strong>
                </p>
              )}
            </div>

            <div className="bg-white dark:bg-[#13141a] border border-slate-200 dark:border-white/5 rounded-2xl p-6 shadow-sm space-y-4">
              <p className="text-sm font-medium text-slate-700 dark:text-slate-300 leading-relaxed">
                {currentQ.question_text}
              </p>
              <div className="space-y-2">
                {currentQ.options?.map((opt, i) => {
                  const isSelected = attempts[attempts.length - 1]?.selectedAnswer === opt;
                  const isCorrect = lastFeedback.correct_answer === opt;
                  return (
                    <div
                      key={i}
                      className={`px-4 py-3 rounded-xl border text-sm leading-relaxed ${
                        isCorrect
                          ? "bg-emerald-50 dark:bg-emerald-900/20 border-emerald-300 dark:border-emerald-800 text-emerald-800 dark:text-emerald-300 font-medium"
                          : isSelected
                          ? "bg-rose-50 dark:bg-rose-900/20 border-rose-300 dark:border-rose-800 text-rose-800 dark:text-rose-300 font-medium"
                          : "bg-slate-50 dark:bg-white/5 border-slate-200 dark:border-white/5 text-slate-500 dark:text-slate-400"
                      }`}
                    >
                      <span className="mr-2 font-bold">{String.fromCharCode(65 + i)}.</span>
                      {opt}
                      {isCorrect && <span className="ml-2 text-emerald-600 dark:text-emerald-400 text-xs font-bold">✓ Correct</span>}
                      {isSelected && !isCorrect && <span className="ml-2 text-rose-600 dark:text-rose-400 text-xs font-bold">✗ Your answer</span>}
                    </div>
                  );
                })}
              </div>
            </div>

            {lastFeedback.explanation && (
              <div className="bg-indigo-50 dark:bg-indigo-950/30 border border-indigo-200 dark:border-indigo-900/40 rounded-2xl p-5">
                <p className="text-xs font-bold text-indigo-700 dark:text-indigo-400 uppercase tracking-wide mb-1.5">
                  💡 Explanation
                </p>
                <p className="text-sm text-slate-700 dark:text-slate-300 leading-relaxed">
                  {lastFeedback.explanation}
                </p>
              </div>
            )}

            <div className="flex items-center justify-between text-xs font-semibold text-slate-500 dark:text-slate-400">
              <div className="flex items-center gap-4">
                <span>✅ {attempts.filter((a) => a.feedback.is_correct).length} correct</span>
                <span>❌ {attempts.filter((a) => !a.feedback.is_correct).length} incorrect</span>
              </div>
            </div>

            <button
              onClick={handleNext}
              className="w-full py-3.5 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white font-bold text-sm transition-all shadow-lg shadow-indigo-500/20"
            >
              {currentIndex + 1 >= questions.length ? "Finish Practice →" : "Next Question →"}
            </button>
          </div>
        )}

        {/* STAGE: SUMMARY */}
        {stage === "summary" && (
          <div className="space-y-6">
            <div className="text-center space-y-2">
              <div className="text-5xl">{accuracy >= 80 ? "🏆" : accuracy >= 50 ? "👍" : "💪"}</div>
              <h2 className="text-2xl font-bold text-slate-900 dark:text-white">Practice Complete</h2>
              <p className="text-slate-500 dark:text-slate-400 text-sm">
                {selectedSkill?.name} · {selectedDifficulty}
              </p>
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
              {[
                { label: "Attempted", value: attempts.length, icon: "📝" },
                { label: "Correct", value: correctCount, icon: "✅" },
                { label: "Incorrect", value: attempts.length - correctCount, icon: "❌" },
                { label: "Accuracy", value: `${accuracy}%`, icon: "📊", highlight: true },
              ].map((stat) => (
                <div
                  key={stat.label}
                  className={`rounded-2xl p-5 border text-center ${
                    stat.highlight
                      ? "bg-indigo-50 dark:bg-indigo-950/30 border-indigo-200 dark:border-indigo-900/40"
                      : "bg-white dark:bg-[#13141a] border-slate-200 dark:border-white/5"
                  }`}
                >
                  <div className="text-2xl mb-1">{stat.icon}</div>
                  <div className={`text-2xl font-bold ${stat.highlight ? "text-indigo-600 dark:text-indigo-400" : "text-slate-900 dark:text-white"}`}>
                    {stat.value}
                  </div>
                  <div className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">{stat.label}</div>
                </div>
              ))}
            </div>

            <div className="bg-amber-50 dark:bg-amber-900/15 border border-amber-200 dark:border-amber-900/40 rounded-2xl p-4">
              <p className="text-xs text-amber-800 dark:text-amber-400 leading-relaxed">
                <strong>Note:</strong> This is your session practice accuracy — your Skill Twin Bayesian estimate updates separately from verified responses.
              </p>
            </div>

            <div className="bg-white dark:bg-[#13141a] border border-slate-200 dark:border-white/5 rounded-2xl p-6 shadow-sm">
              <h3 className="font-bold text-slate-900 dark:text-white mb-4 text-sm">Question Review</h3>
              <div className="space-y-3">
                {attempts.map((a, i) => (
                  <div key={i} className="flex items-start gap-3 py-3 border-b border-slate-100 dark:border-white/5 last:border-0">
                    <span className="text-base mt-0.5">{a.feedback.is_correct ? "✅" : "❌"}</span>
                    <div className="flex-1 min-w-0">
                      <p className="text-sm text-slate-800 dark:text-slate-200 leading-snug">{a.question.question_text}</p>
                      <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">
                        Your answer:{" "}
                        <span className={a.feedback.is_correct ? "text-emerald-600 dark:text-emerald-400 font-semibold" : "text-rose-600 dark:text-rose-400 font-semibold"}>
                          {a.selectedAnswer}
                        </span>
                        {!a.feedback.is_correct && a.feedback.correct_answer && (
                          <span>
                            {" "}→ Correct:{" "}
                            <span className="text-emerald-600 dark:text-emerald-400 font-semibold">{a.feedback.correct_answer}</span>
                          </span>
                        )}
                      </p>
                    </div>
                    <span className="text-xs text-slate-400 flex-shrink-0">{a.responseTimeSeconds}s</span>
                  </div>
                ))}
              </div>
            </div>

            <div className="flex gap-3">
              <button
                onClick={handleRestart}
                className="flex-1 py-3 rounded-xl bg-white dark:bg-white/5 border border-slate-200 dark:border-white/10 text-slate-700 dark:text-slate-300 hover:bg-slate-50 dark:hover:bg-white/10 font-semibold transition-colors text-sm"
              >
                Practice Again
              </button>
              <Link
                href="/dashboard"
                className="flex-1 py-3 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white font-semibold transition-all text-sm text-center"
              >
                Back to Dashboard
              </Link>
            </div>
          </div>
        )}
      </div>
    </AppShell>
  );
}
