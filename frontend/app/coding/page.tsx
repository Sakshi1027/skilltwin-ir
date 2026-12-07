"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { getDevUserId } from "../../services/devSession";
import {
  getCodingLanguages,
  getCodingQuestions,
  CodingLanguagesResponse,
  CodingQuestionListItem,
} from "../../services/api";
import { AppShell } from "../../components/layout/AppShell";

const DIFFICULTY_CONFIG: Record<string, { label: string; bg: string; text: string; border: string }> = {
  easy:   { label: "Easy",   bg: "bg-emerald-50 dark:bg-emerald-900/20", text: "text-emerald-700 dark:text-emerald-400", border: "border-emerald-200 dark:border-emerald-900/40" },
  medium: { label: "Medium", bg: "bg-amber-50 dark:bg-amber-900/20",    text: "text-amber-700 dark:text-amber-400",    border: "border-amber-200 dark:border-amber-900/40" },
  hard:   { label: "Hard",   bg: "bg-rose-50 dark:bg-rose-900/20",      text: "text-rose-700 dark:text-rose-400",      border: "border-rose-200 dark:border-rose-900/40" },
};

const LANGUAGE_LABELS: Record<string, string> = {
  python: "Python 3",
  cpp: "C++17",
  java: "Java 21",
};

export default function CodingQuestionsPage() {
  const router = useRouter();
  const [questions, setQuestions] = useState<CodingQuestionListItem[]>([]);
  const [langInfo, setLangInfo] = useState<CodingLanguagesResponse | null>(null);
  const [difficulty, setDifficulty] = useState<string>("");
  const [language, setLanguage] = useState<string>("");
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const uid = getDevUserId();
    if (!uid) { router.push("/login"); return; }

    getCodingLanguages()
      .then((res) => setLangInfo(res))
      .catch(() => setLangInfo(null));
  }, [router]);

  useEffect(() => {
    setLoading(true);
    setError(null);
    getCodingQuestions({
      difficulty: difficulty || undefined,
      language: language || undefined,
    })
      .then((data) => { setQuestions(data); setLoading(false); })
      .catch((err) => { setError(err instanceof Error ? err.message : "Failed to load"); setLoading(false); });
  }, [difficulty, language]);

  const executableLangs = langInfo?.supported_languages || ["python", "cpp", "java"];
  const difficultyFilters = ["", "easy", "medium", "hard"];

  return (
    <AppShell>
      <div className="space-y-6 animate-fade-in">
        {/* Header */}
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold text-slate-900 dark:text-white">Coding Environment</h1>
            <p className="text-sm text-slate-500 dark:text-slate-400 mt-0.5">Solve algorithmic challenges in an isolated sandbox</p>
          </div>
          <div className="flex items-center gap-3">
            {langInfo && (
              <span className={`text-xs font-semibold px-3 py-1.5 rounded-full border ${
                langInfo.sandbox_available
                  ? "bg-emerald-50 dark:bg-emerald-900/20 text-emerald-700 dark:text-emerald-400 border-emerald-200 dark:border-emerald-900/40"
                  : "bg-rose-50 dark:bg-rose-900/20 text-rose-700 dark:text-rose-400 border-rose-200 dark:border-rose-900/40"
              }`}>
                {langInfo.sandbox_available
                  ? `🟢 Sandbox Ready (${executableLangs.map((l) => LANGUAGE_LABELS[l] || l).join(", ")})`
                  : "🔴 Sandbox Unavailable"}
              </span>
            )}
            <Link href="/coding/history" className="px-4 py-2 text-sm font-semibold rounded-xl bg-slate-900 dark:bg-white text-white dark:text-slate-900 hover:bg-slate-700 dark:hover:bg-slate-100 transition-colors">
              History
            </Link>
          </div>
        </div>

        {/* Filters */}
        <div className="bg-white dark:bg-[#13141a] rounded-2xl border border-slate-200 dark:border-white/5 shadow-sm p-5 flex flex-wrap items-center gap-4">
          {/* Difficulty filter chips */}
          <div className="flex items-center gap-2 flex-wrap">
            <span className="text-xs font-semibold text-slate-500 dark:text-slate-400 uppercase whitespace-nowrap">Difficulty:</span>
            {difficultyFilters.map((d) => (
              <button
                key={d || "all"}
                onClick={() => setDifficulty(d)}
                className={`px-3 py-1.5 rounded-lg text-xs font-bold border transition-all ${
                  difficulty === d
                    ? "bg-indigo-600 text-white border-indigo-600 shadow-md"
                    : "bg-white dark:bg-white/5 border-slate-200 dark:border-white/10 text-slate-600 dark:text-slate-400 hover:border-indigo-300 dark:hover:border-indigo-700"
                }`}
              >
                {d ? d.charAt(0).toUpperCase() + d.slice(1) : "All"}
              </button>
            ))}
          </div>

          {/* Language filter */}
          <div className="flex items-center gap-2">
            <span className="text-xs font-semibold text-slate-500 dark:text-slate-400 uppercase whitespace-nowrap">Language:</span>
            <select
              value={language}
              onChange={(e) => setLanguage(e.target.value)}
              className="px-3 py-2 text-sm rounded-xl border border-slate-200 dark:border-white/10 bg-white dark:bg-[#1a1b22] text-slate-800 dark:text-slate-200 focus:outline-none focus:ring-2 focus:ring-indigo-500"
            >
              <option value="">All Languages</option>
              {executableLangs.map((lang) => (
                <option key={lang} value={lang}>{LANGUAGE_LABELS[lang] || lang}</option>
              ))}
            </select>
          </div>
        </div>

        {/* Question list */}
        {loading ? (
          <div className="space-y-3">
            {[1, 2, 3].map((i) => (
              <div key={i} className="bg-white dark:bg-[#13141a] rounded-2xl border border-slate-200 dark:border-white/5 p-5 animate-pulse">
                <div className="h-5 bg-slate-200 dark:bg-white/10 rounded w-1/2 mb-3" />
                <div className="h-3 bg-slate-100 dark:bg-white/5 rounded w-3/4" />
              </div>
            ))}
          </div>
        ) : error ? (
          <div className="bg-rose-50 dark:bg-rose-900/20 border border-rose-200 dark:border-rose-900/40 rounded-2xl p-6 text-rose-700 dark:text-rose-400 text-sm">{error}</div>
        ) : questions.length === 0 ? (
          <div className="bg-white dark:bg-[#13141a] rounded-2xl border border-slate-200 dark:border-white/5 p-12 text-center text-slate-500 dark:text-slate-400">
            No coding problems match the selected filters.
          </div>
        ) : (
          <div className="space-y-3">
            {questions.map((q) => {
              const diff = DIFFICULTY_CONFIG[q.difficulty] ?? DIFFICULTY_CONFIG.medium;
              return (
                <div
                  key={q.id}
                  className="bg-white dark:bg-[#13141a] rounded-2xl border border-slate-200 dark:border-white/5 p-5 shadow-sm hover:border-indigo-300 dark:hover:border-indigo-700 hover:shadow-md transition-all flex flex-col sm:flex-row sm:items-center justify-between gap-4"
                >
                  <div className="space-y-2">
                    <div className="flex flex-wrap items-center gap-2.5">
                      <Link href={`/coding/${q.id}`} className="text-base font-bold text-slate-900 dark:text-white hover:text-indigo-600 dark:hover:text-indigo-400 transition-colors">
                        {q.title}
                      </Link>
                      <span className={`text-xs font-bold px-2.5 py-0.5 rounded-full border capitalize ${diff.bg} ${diff.text} ${diff.border}`}>
                        {diff.label}
                      </span>
                    </div>
                    <div className="flex flex-wrap items-center gap-2 text-xs text-slate-500 dark:text-slate-400">
                      {q.skills.map((s) => (
                        <span key={s.id} className="px-2 py-0.5 rounded-md bg-slate-100 dark:bg-white/10 text-slate-700 dark:text-slate-300 font-medium">{s.name}</span>
                      ))}
                      <span className="text-slate-300 dark:text-white/20">•</span>
                      <span>⏱ {q.time_limit_seconds}s</span>
                      <span className="text-slate-300 dark:text-white/20">•</span>
                      <span>💾 {q.memory_limit_mb} MB</span>
                    </div>
                  </div>
                  <Link
                    href={`/coding/${q.id}`}
                    className="px-4 py-2 rounded-xl bg-indigo-600 text-white text-sm font-semibold hover:bg-indigo-700 transition-colors shadow-sm flex-shrink-0 text-center"
                  >
                    Solve →
                  </Link>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </AppShell>
  );
}
