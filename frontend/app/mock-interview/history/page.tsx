"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { getDevUserId } from "../../../services/devSession";
import { listMockInterviews, MockInterviewHistoryItem } from "../../../services/api";
import { AppShell } from "../../../components/layout/AppShell";

export default function MockInterviewHistoryPage() {
  const router = useRouter();
  const [items, setItems] = useState<MockInterviewHistoryItem[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const uid = getDevUserId();
    if (!uid) {
      router.push("/login");
      return;
    }

    listMockInterviews(uid)
      .then((data) => {
        setItems(data);
        setLoading(false);
      })
      .catch((err) => {
        setError(err instanceof Error ? err.message : "Failed to load interview history");
        setLoading(false);
      });
  }, [router]);

  return (
    <AppShell>
      <div className="space-y-6 animate-fade-in">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold text-slate-900 dark:text-white">Mock Interview History</h1>
            <p className="text-sm text-slate-500 dark:text-slate-400 mt-0.5">Review past sessions and feedback reports</p>
          </div>
          <Link
            href="/mock-interview"
            className="px-4 py-2 rounded-xl bg-indigo-600 text-white text-sm font-semibold hover:bg-indigo-700 transition-colors shadow-sm"
          >
            + New Mock Interview
          </Link>
        </div>

        {loading ? (
          <div className="bg-white dark:bg-[#13141a] rounded-2xl border border-slate-200 dark:border-white/5 p-12 text-center text-slate-500 dark:text-slate-400 animate-pulse">
            Loading interview history…
          </div>
        ) : error ? (
          <div className="bg-rose-50 dark:bg-rose-900/20 border border-rose-200 dark:border-rose-900/40 rounded-2xl p-6 text-rose-700 dark:text-rose-300 text-sm">
            {error}
          </div>
        ) : items.length === 0 ? (
          <div className="bg-white dark:bg-[#13141a] rounded-2xl border border-slate-200 dark:border-white/5 p-12 text-center space-y-3">
            <p className="text-slate-600 dark:text-slate-400">You have not taken any mock interviews yet.</p>
            <Link
              href="/mock-interview"
              className="inline-block px-4 py-2 rounded-xl bg-indigo-600 text-white text-sm font-semibold hover:bg-indigo-700"
            >
              Start Your First Mock Interview
            </Link>
          </div>
        ) : (
          <div className="space-y-3">
            {items.map((item) => (
              <div
                key={item.id}
                className="bg-white dark:bg-[#13141a] rounded-2xl border border-slate-200 dark:border-white/5 p-5 shadow-sm flex flex-col sm:flex-row sm:items-center justify-between gap-4 hover:border-indigo-300 dark:hover:border-indigo-700 transition-all"
              >
                <div className="space-y-1">
                  <div className="flex items-center gap-2.5 flex-wrap">
                    <span className="font-bold text-slate-900 dark:text-white">
                      {item.role_name || "Technical"} — {item.interview_type.replace("_", " ")}
                    </span>
                    <span className={`text-xs px-2.5 py-0.5 rounded-full font-semibold ${
                      item.status === "COMPLETED"
                        ? "bg-emerald-50 dark:bg-emerald-900/30 text-emerald-700 dark:text-emerald-300"
                        : "bg-amber-50 dark:bg-amber-900/30 text-amber-700 dark:text-amber-300"
                    }`}>
                      {item.status}
                    </span>
                  </div>
                  <p className="text-xs text-slate-500 dark:text-slate-400 capitalize">
                    Difficulty: {item.difficulty} · Answered: {item.answered_count}/{item.total_questions} ·{" "}
                    {new Date(item.started_at).toLocaleString()}
                  </p>
                </div>

                <div className="flex items-center gap-3">
                  {item.overall_score !== null && (
                    <span className="text-sm font-bold text-indigo-600 dark:text-indigo-400">
                      {item.overall_score}/{item.max_possible_score}
                    </span>
                  )}
                  <Link
                    href={item.status === "IN_PROGRESS" ? `/mock-interview/${item.id}` : `/mock-interview/${item.id}/report`}
                    className="px-4 py-2 rounded-xl bg-slate-900 dark:bg-white text-white dark:text-slate-900 text-xs font-semibold hover:bg-slate-800 dark:hover:bg-slate-100 transition-colors"
                  >
                    {item.status === "IN_PROGRESS" ? "Resume →" : "View Report →"}
                  </Link>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </AppShell>
  );
}
