"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { getDevUserId } from "../../../services/devSession";
import {
  getCodingSubmissionHistory,
  getCodingSubmissionDetail,
  CodingSubmissionHistoryItem,
  CodingSubmissionRead,
} from "../../../services/api";
import { AppShell } from "../../../components/layout/AppShell";

const STATUS_BADGE: Record<string, string> = {
  ACCEPTED: "bg-emerald-50 dark:bg-emerald-900/30 text-emerald-700 dark:text-emerald-300 border-emerald-200 dark:border-emerald-800",
  WRONG_ANSWER: "bg-rose-50 dark:bg-rose-900/30 text-rose-700 dark:text-rose-300 border-rose-200 dark:border-rose-800",
  COMPILATION_ERROR: "bg-amber-50 dark:bg-amber-900/30 text-amber-700 dark:text-amber-300 border-amber-200 dark:border-amber-800",
  RUNTIME_ERROR: "bg-orange-50 dark:bg-orange-900/30 text-orange-700 dark:text-orange-300 border-orange-200 dark:border-orange-800",
  TIME_LIMIT_EXCEEDED: "bg-purple-50 dark:bg-purple-900/30 text-purple-700 dark:text-purple-300 border-purple-200 dark:border-purple-800",
  MEMORY_LIMIT_EXCEEDED: "bg-fuchsia-50 dark:bg-fuchsia-900/30 text-fuchsia-700 dark:text-fuchsia-300 border-fuchsia-200 dark:border-fuchsia-800",
  INTERNAL_ERROR: "bg-slate-100 dark:bg-white/10 text-slate-700 dark:text-slate-300 border-slate-200 dark:border-white/20",
};

export default function CodingHistoryPage() {
  const router = useRouter();
  const [history, setHistory] = useState<CodingSubmissionHistoryItem[]>([]);
  const [selected, setSelected] = useState<CodingSubmissionRead | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [detailLoading, setDetailLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const uid = getDevUserId();
    if (!uid) {
      router.push("/login");
      return;
    }

    getCodingSubmissionHistory(uid)
      .then((rows) => {
        setHistory(rows);
        setLoading(false);
        if (rows.length > 0) {
          handleInspect(rows[0].id, uid);
        }
      })
      .catch((err) => {
        setError(err instanceof Error ? err.message : "Failed to load submission history");
        setLoading(false);
      });
  }, [router]);

  const handleInspect = async (submissionId: number, explicitUid?: number) => {
    const uid = explicitUid || getDevUserId();
    if (!uid) return;
    setDetailLoading(true);
    try {
      const detail = await getCodingSubmissionDetail(submissionId, uid);
      setSelected(detail);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load submission detail");
    } finally {
      setDetailLoading(false);
    }
  };

  return (
    <AppShell>
      <div className="space-y-6 animate-fade-in">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold text-slate-900 dark:text-white">Coding Submission History</h1>
            <p className="text-sm text-slate-500 dark:text-slate-400 mt-0.5">Inspect past verdicts, test counts, and submitted code</p>
          </div>
          <Link
            href="/coding"
            className="px-4 py-2 rounded-xl bg-indigo-600 text-white text-sm font-semibold hover:bg-indigo-700 transition-colors shadow-sm"
          >
            ← Back to Coding Problems
          </Link>
        </div>

        {loading ? (
          <div className="bg-white dark:bg-[#13141a] rounded-2xl border border-slate-200 dark:border-white/5 p-12 text-center text-slate-500 dark:text-slate-400 animate-pulse">
            Loading submission history…
          </div>
        ) : error ? (
          <div className="bg-rose-50 dark:bg-rose-900/20 border border-rose-200 dark:border-rose-900/40 rounded-2xl p-6 text-rose-700 dark:text-rose-300 text-sm">
            {error}
          </div>
        ) : history.length === 0 ? (
          <div className="bg-white dark:bg-[#13141a] rounded-2xl border border-slate-200 dark:border-white/5 p-12 text-center space-y-3">
            <p className="text-slate-600 dark:text-slate-400">You have not submitted any coding solutions yet.</p>
            <Link
              href="/coding"
              className="inline-block px-4 py-2 rounded-xl bg-indigo-600 text-white text-sm font-semibold hover:bg-indigo-700"
            >
              Browse Coding Problems
            </Link>
          </div>
        ) : (
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
            <div className="lg:col-span-5 space-y-3">
              {history.map((item) => (
                <button
                  key={item.id}
                  onClick={() => handleInspect(item.id)}
                  className={`w-full text-left p-4 rounded-2xl border transition-all ${
                    selected?.id === item.id
                      ? "bg-indigo-50/70 dark:bg-indigo-950/30 border-indigo-400 dark:border-indigo-600 shadow-sm"
                      : "bg-white dark:bg-[#13141a] border-slate-200 dark:border-white/5 hover:border-indigo-300 dark:hover:border-indigo-700"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-bold text-slate-900 dark:text-white text-sm">{item.question_title}</span>
                    <span className={`text-xs font-bold px-2.5 py-0.5 rounded-full border ${STATUS_BADGE[item.status] || "bg-slate-100 text-slate-700"}`}>
                      {item.status}
                    </span>
                  </div>
                  <div className="mt-2 flex flex-wrap items-center gap-3 text-xs text-slate-500 dark:text-slate-400">
                    <span className="uppercase font-semibold">{item.language}</span>
                    <span>{item.passed_tests}/{item.total_tests} passed</span>
                    {item.execution_time_ms !== null && <span>{item.execution_time_ms} ms</span>}
                    <span>{new Date(item.submitted_at).toLocaleString()}</span>
                  </div>
                </button>
              ))}
            </div>

            <div className="lg:col-span-7">
              {detailLoading ? (
                <div className="bg-white dark:bg-[#13141a] rounded-2xl border border-slate-200 dark:border-white/5 p-8 text-center text-slate-500 dark:text-slate-400 animate-pulse">
                  Loading submission details…
                </div>
              ) : selected ? (
                <div className="bg-white dark:bg-[#13141a] rounded-2xl border border-slate-200 dark:border-white/5 p-6 space-y-4 shadow-sm">
                  <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 dark:border-white/10 pb-4">
                    <div>
                      <h2 className="text-lg font-bold text-slate-900 dark:text-white">
                        {selected.question_title || `Problem #${selected.coding_question_id}`}
                      </h2>
                      <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
                        Submission #{selected.id} · {new Date(selected.submitted_at).toLocaleString()}
                      </p>
                    </div>
                    <Link
                      href={`/coding/${selected.coding_question_id}`}
                      className="px-3.5 py-1.5 rounded-xl bg-indigo-50 dark:bg-indigo-900/30 text-indigo-700 dark:text-indigo-300 text-xs font-semibold hover:bg-indigo-100 dark:hover:bg-indigo-900/50"
                    >
                      Open in Editor →
                    </Link>
                  </div>

                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
                    <div className="p-3 rounded-xl bg-slate-50 dark:bg-white/5 border border-slate-200 dark:border-white/10">
                      <span className="text-slate-500 dark:text-slate-400 block">Status</span>
                      <span className="font-bold text-slate-900 dark:text-white">{selected.status}</span>
                    </div>
                    <div className="p-3 rounded-xl bg-slate-50 dark:bg-white/5 border border-slate-200 dark:border-white/10">
                      <span className="text-slate-500 dark:text-slate-400 block">Test Cases</span>
                      <span className="font-bold text-slate-900 dark:text-white">{selected.passed_tests} / {selected.total_tests}</span>
                    </div>
                    <div className="p-3 rounded-xl bg-slate-50 dark:bg-white/5 border border-slate-200 dark:border-white/10">
                      <span className="text-slate-500 dark:text-slate-400 block">Language</span>
                      <span className="font-bold text-slate-900 dark:text-white uppercase">{selected.language}</span>
                    </div>
                    <div className="p-3 rounded-xl bg-slate-50 dark:bg-white/5 border border-slate-200 dark:border-white/10">
                      <span className="text-slate-500 dark:text-slate-400 block">Skill Twin</span>
                      <span className="font-bold text-slate-900 dark:text-white">
                        {selected.skill_twin_eligible ? "Updated" : "Excluded"}
                      </span>
                    </div>
                  </div>

                  {selected.compile_output && (
                    <div>
                      <span className="text-xs font-bold text-amber-600 dark:text-amber-400 block mb-1">Compile Output</span>
                      <pre className="bg-slate-900 text-amber-200 p-3 rounded-xl text-xs font-mono overflow-x-auto whitespace-pre-wrap">
                        {selected.compile_output}
                      </pre>
                    </div>
                  )}

                  {selected.runtime_output && (
                    <div>
                      <span className="text-xs font-bold text-rose-600 dark:text-rose-400 block mb-1">Runtime Output</span>
                      <pre className="bg-slate-900 text-rose-200 p-3 rounded-xl text-xs font-mono overflow-x-auto whitespace-pre-wrap">
                        {selected.runtime_output}
                      </pre>
                    </div>
                  )}

                  <div>
                    <span className="text-xs font-bold text-slate-700 dark:text-slate-300 block mb-1">Submitted Source Code</span>
                    <pre className="bg-slate-900 text-slate-100 p-4 rounded-xl text-xs font-mono overflow-x-auto whitespace-pre">
                      {selected.source_code}
                    </pre>
                  </div>
                </div>
              ) : null}
            </div>
          </div>
        )}
      </div>
    </AppShell>
  );
}
