"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { getDevUserId } from "../../services/devSession";
import { getRoles, startMockInterview, Role } from "../../services/api";
import { AppShell } from "../../components/layout/AppShell";

const INTERVIEW_TYPES = [
  { id: "technical",        label: "Technical Interview",       desc: "Programming, Web, Databases & DSA concepts", icon: "💻" },
  { id: "dsa",              label: "Data Structures & Algorithms", desc: "Arrays, Hashing, Trees, Graphs & DP",   icon: "🧮" },
  { id: "cs_fundamentals",  label: "CS Fundamentals",           desc: "OS, DBMS, Networks & OOP",                icon: "📚" },
  { id: "mixed_technical",  label: "Mixed Technical",           desc: "Broad coverage across all tech domains",   icon: "🎯" },
];

const DIFFICULTIES = [
  { id: "easy",   label: "Easy",   color: "text-emerald-700 dark:text-emerald-400" },
  { id: "medium", label: "Medium", color: "text-amber-700 dark:text-amber-400" },
  { id: "hard",   label: "Hard",   color: "text-rose-700 dark:text-rose-400" },
  { id: "mixed",  label: "Mixed",  color: "text-indigo-700 dark:text-indigo-400" },
];

const QUESTION_COUNTS = [5, 10, 15];
const DURATIONS = [15, 30, 45];

export default function MockInterviewConfigPage() {
  const router = useRouter();
  const [roles, setRoles] = useState<Role[]>([]);
  const [roleId, setRoleId] = useState<number | null>(null);
  const [interviewType, setInterviewType] = useState<string>("mixed_technical");
  const [difficulty, setDifficulty] = useState<string>("mixed");
  const [totalQuestions, setTotalQuestions] = useState<number>(5);
  const [durationMinutes, setDurationMinutes] = useState<number>(30);

  const [loading, setLoading] = useState<boolean>(true);
  const [starting, setStarting] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const uid = getDevUserId();
    if (!uid) {
      router.push("/login");
      return;
    }

    getRoles()
      .then((list) => {
        setRoles(list);
        if (list.length > 0) setRoleId(list[0].id);
        setLoading(false);
      })
      .catch((err) => {
        setError(err instanceof Error ? err.message : "Failed to load roles");
        setLoading(false);
      });
  }, [router]);

  const handleStart = async () => {
    const uid = getDevUserId();
    if (!uid || !roleId || starting) return;

    setStarting(true);
    setError(null);
    try {
      const session = await startMockInterview(uid, {
        role_id: roleId,
        interview_type: interviewType,
        difficulty,
        total_questions: totalQuestions,
        duration_minutes: durationMinutes,
      });
      router.push(`/mock-interview/${session.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to start mock interview");
      setStarting(false);
    }
  };

  return (
    <AppShell>
      <div className="max-w-4xl mx-auto space-y-6 animate-fade-in">
        {/* Header */}
        <div className="flex items-center justify-between gap-4 flex-wrap">
          <div>
            <h1 className="text-2xl font-bold text-slate-900 dark:text-white">Mock Interview Simulator</h1>
            <p className="text-sm text-slate-500 dark:text-slate-400 mt-0.5">Configure and start your interview session</p>
          </div>
          <Link
            href="/mock-interview/history"
            className="px-4 py-2 rounded-xl bg-white dark:bg-white/5 border border-slate-200 dark:border-white/10 text-slate-700 dark:text-slate-300 text-sm font-semibold hover:bg-slate-50 dark:hover:bg-white/10 transition-colors shadow-sm"
          >
            Interview History →
          </Link>
        </div>

        {error && (
          <div className="p-4 rounded-xl bg-rose-50 dark:bg-rose-900/20 border border-rose-200 dark:border-rose-900/40 text-rose-700 dark:text-rose-400 text-sm">{error}</div>
        )}

        {loading ? (
          <div className="bg-white dark:bg-[#13141a] rounded-2xl border border-slate-200 dark:border-white/5 p-8 text-center text-slate-500 dark:text-slate-400 animate-pulse">
            Loading target roles…
          </div>
        ) : (
          <div className="bg-white dark:bg-[#13141a] rounded-2xl border border-slate-200 dark:border-white/5 shadow-sm p-6 space-y-6">
            {/* Interview Type */}
            <div className="space-y-3">
              <label className="block text-sm font-bold text-slate-800 dark:text-slate-200">Interview Type</label>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                {INTERVIEW_TYPES.map((t) => (
                  <button
                    key={t.id}
                    type="button"
                    onClick={() => setInterviewType(t.id)}
                    className={`text-left p-4 rounded-xl border transition-all ${
                      interviewType === t.id
                        ? "bg-indigo-50 dark:bg-indigo-900/30 border-indigo-500 ring-1 ring-indigo-500"
                        : "bg-slate-50 dark:bg-white/5 border-slate-200 dark:border-white/10 hover:border-indigo-300 dark:hover:border-indigo-700"
                    }`}
                  >
                    <div className="flex items-center gap-2 mb-1">
                      <span className="text-xl">{t.icon}</span>
                      <span className="text-sm font-bold text-slate-900 dark:text-white">{t.label}</span>
                    </div>
                    <p className="text-xs text-slate-500 dark:text-slate-400">{t.desc}</p>
                  </button>
                ))}
              </div>
            </div>

            {/* Target Role */}
            <div className="space-y-2">
              <label className="block text-sm font-bold text-slate-800 dark:text-slate-200">Target Role</label>
              <select
                value={roleId ?? ""}
                onChange={(e) => setRoleId(Number(e.target.value))}
                className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 dark:border-white/10 bg-white dark:bg-[#1a1b22] text-sm text-slate-900 dark:text-slate-200 focus:outline-none focus:ring-2 focus:ring-indigo-500"
              >
                {roles.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
              </select>
            </div>

            {/* Difficulty */}
            <div className="space-y-2">
              <label className="block text-sm font-bold text-slate-800 dark:text-slate-200">Difficulty</label>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                {DIFFICULTIES.map((d) => (
                  <button
                    key={d.id}
                    type="button"
                    onClick={() => setDifficulty(d.id)}
                    className={`py-2.5 px-3 rounded-xl border text-sm font-bold transition-all ${
                      difficulty === d.id
                        ? "bg-indigo-600 text-white border-indigo-600 shadow-md"
                        : `bg-white dark:bg-white/5 border-slate-200 dark:border-white/10 ${d.color} hover:bg-slate-50 dark:hover:bg-white/10`
                    }`}
                  >
                    {d.label}
                  </button>
                ))}
              </div>
            </div>

            {/* Count & Duration */}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-5">
              <div className="space-y-2">
                <label className="block text-sm font-bold text-slate-800 dark:text-slate-200">Questions</label>
                <div className="flex gap-2">
                  {QUESTION_COUNTS.map((cnt) => (
                    <button
                      key={cnt}
                      type="button"
                      onClick={() => setTotalQuestions(cnt)}
                      className={`flex-1 py-2.5 rounded-xl border text-sm font-bold transition-all ${
                        totalQuestions === cnt
                          ? "bg-slate-900 dark:bg-white text-white dark:text-slate-900 border-slate-900 dark:border-white"
                          : "bg-white dark:bg-white/5 text-slate-700 dark:text-slate-300 border-slate-200 dark:border-white/10 hover:bg-slate-50 dark:hover:bg-white/10"
                      }`}
                    >{cnt}</button>
                  ))}
                </div>
              </div>
              <div className="space-y-2">
                <label className="block text-sm font-bold text-slate-800 dark:text-slate-200">Duration</label>
                <div className="flex gap-2">
                  {DURATIONS.map((mins) => (
                    <button
                      key={mins}
                      type="button"
                      onClick={() => setDurationMinutes(mins)}
                      className={`flex-1 py-2.5 rounded-xl border text-sm font-bold transition-all ${
                        durationMinutes === mins
                          ? "bg-slate-900 dark:bg-white text-white dark:text-slate-900 border-slate-900 dark:border-white"
                          : "bg-white dark:bg-white/5 text-slate-700 dark:text-slate-300 border-slate-200 dark:border-white/10 hover:bg-slate-50 dark:hover:bg-white/10"
                      }`}
                    >{mins}m</button>
                  ))}
                </div>
              </div>
            </div>

            {/* CTA */}
            <button
              type="button"
              onClick={handleStart}
              disabled={starting || !roleId}
              className="w-full py-3.5 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white font-bold text-sm shadow-lg shadow-indigo-500/20 disabled:opacity-50 transition-all"
            >
              {starting ? "Starting Interview…" : "Start Mock Interview →"}
            </button>
          </div>
        )}
      </div>
    </AppShell>
  );
}
