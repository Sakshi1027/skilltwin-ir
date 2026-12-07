"use client";

/**
 * app/skill-twin/page.tsx – Dynamic Skill Twin (redesigned with AppShell)
 * All logic is preserved; only the visual layer is updated.
 */

import { useEffect, useState, useCallback } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { getDevUserId } from "../../services/devSession";
import {
  getSkillTwin,
  recomputeSkillTwin,
  SkillTwinEntry,
  SkillTwinResponse,
} from "../../services/api";
import { AppShell } from "../../components/layout/AppShell";
import { ProgressRing } from "../../components/ui/ProgressRing";

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

type DimStatus = "available" | "insufficient_evidence" | "not_yet_supported";

function statusPill(status: DimStatus) {
  if (status === "available")
    return <span className="inline-block text-xs font-semibold px-2 py-0.5 rounded-full bg-emerald-100 dark:bg-emerald-900/30 text-emerald-700 dark:text-emerald-400">Available</span>;
  if (status === "insufficient_evidence")
    return <span className="inline-block text-xs font-semibold px-2 py-0.5 rounded-full bg-amber-100 dark:bg-amber-900/30 text-amber-700 dark:text-amber-400">Insufficient evidence</span>;
  return <span className="inline-block text-xs font-semibold px-2 py-0.5 rounded-full bg-slate-100 dark:bg-white/10 text-slate-500 dark:text-slate-400">Not supported</span>;
}

function MiniBar({ value }: { value: number }) {
  const pct = Math.round(value * 100);
  const color = pct >= 70 ? "bg-emerald-500" : pct >= 50 ? "bg-amber-500" : "bg-rose-500";
  return (
    <div className="mt-1 h-1.5 w-full rounded-full bg-slate-100 dark:bg-white/10 overflow-hidden">
      <div className={`h-full rounded-full transition-all ${color}`} style={{ width: `${pct}%` }} />
    </div>
  );
}

function DimRow({ label, status, value, note, extra }: {
  label: string;
  status: DimStatus;
  value: React.ReactNode;
  note: string;
  extra?: React.ReactNode;
}) {
  return (
    <div className="border-t border-slate-100 dark:border-white/5 pt-3 mt-3">
      <div className="flex items-center justify-between gap-2 flex-wrap">
        <span className="text-xs font-semibold text-slate-500 dark:text-slate-400 uppercase tracking-wide">{label}</span>
        {statusPill(status)}
      </div>
      <div className="mt-1 text-sm text-slate-800 dark:text-slate-200">{value}</div>
      {extra}
      <p className="mt-1 text-xs text-slate-400 dark:text-slate-500 italic">{note}</p>
    </div>
  );
}

function SkillCard({ entry }: { entry: SkillTwinEntry }) {
  const { dimensions: d } = entry;
  const kEst = entry.knowledge_estimate;
  const kUnc = entry.uncertainty;
  const n = entry.observed_response_count;
  const pct = n > 0 ? Math.round(kEst * 100) : 0;
  const profLevel = pct >= 70 ? "Strong" : pct >= 50 ? "Intermediate" : "Beginner";
  const profColor = pct >= 70 ? "text-emerald-600 dark:text-emerald-400" : pct >= 50 ? "text-amber-600 dark:text-amber-400" : "text-rose-600 dark:text-rose-400";

  return (
    <div className="bg-white dark:bg-[#13141a] rounded-2xl border border-slate-200 dark:border-white/5 shadow-sm p-6 hover:shadow-md transition-shadow">
      <div className="flex items-start gap-4">
        {/* Ring */}
        <div className="flex-shrink-0">
          <ProgressRing value={pct} size={64} strokeWidth={6} />
        </div>

        <div className="flex-1 min-w-0">
          <div className="flex items-start justify-between gap-2 flex-wrap">
            <div>
              <h3 className="font-bold text-slate-900 dark:text-white text-base">{entry.skill_name}</h3>
              {entry.skill_category && (
                <span className="text-xs text-slate-400 dark:text-slate-500">{entry.skill_category}</span>
              )}
            </div>
            <span className={`text-sm font-bold ${profColor}`}>{n > 0 ? profLevel : "No data"}</span>
          </div>

          {/* Bayesian params */}
          <div className="mt-2 flex flex-wrap gap-3 text-xs text-slate-400 dark:text-slate-500">
            <span>α = {entry.alpha.toFixed(1)}</span>
            <span>β = {entry.beta.toFixed(1)}</span>
            <span>± {(kUnc * 100).toFixed(1)}% uncertainty</span>
            <span>{n} observation{n !== 1 ? "s" : ""}</span>
          </div>

          {/* Dimensions */}
          <DimRow
            label="Estimated Knowledge"
            status={d.knowledge.status}
            value={
              d.knowledge.value !== null
                ? `${(d.knowledge.value * 100).toFixed(1)}% ± ${((d.knowledge.uncertainty ?? 0) * 100).toFixed(1)}%`
                : "No observations yet"
            }
            note={d.knowledge.note}
            extra={d.knowledge.value !== null ? <MiniBar value={d.knowledge.value} /> : undefined}
          />
          <DimRow
            label="Time Efficiency"
            status={d.time_efficiency.status}
            value={
              d.time_efficiency.median_response_time_seconds !== null
                ? `Median ${d.time_efficiency.median_response_time_seconds}s / question`
                : "No data"
            }
            note={d.time_efficiency.note}
          />
          <DimRow
            label="Error Stability"
            status={d.error_stability.status as DimStatus}
            value={
              d.error_stability.value !== null
                ? `${(d.error_stability.value * 100).toFixed(1)}% consistency`
                : "Insufficient data"
            }
            note={d.error_stability.note}
          />
        </div>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Page
// ---------------------------------------------------------------------------

export default function SkillTwinPage() {
  const router = useRouter();
  const [data, setData] = useState<SkillTwinResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [recomputing, setRecomputing] = useState(false);

  const fetchData = useCallback(async () => {
    const userId = getDevUserId();
    if (!userId) {
      router.replace("/onboarding");
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const d = await getSkillTwin(userId);
      setData(d);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Failed to load");
    } finally {
      setLoading(false);
    }
  }, [router]);

  useEffect(() => { fetchData(); }, [fetchData]);

  const handleRecompute = async () => {
    const userId = getDevUserId();
    if (!userId || recomputing) return;
    setRecomputing(true);
    try {
      await recomputeSkillTwin(userId);
      const d = await getSkillTwin(userId);
      setData(d);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Recompute failed");
    } finally {
      setRecomputing(false);
    }
  };

  if (loading) {
    return (
      <AppShell>
        <div className="flex items-center justify-center min-h-[60vh]">
          <div className="text-center space-y-4">
            <div className="w-16 h-16 rounded-full bg-indigo-100 dark:bg-indigo-900/30 flex items-center justify-center mx-auto animate-pulse">
              <span className="text-2xl">🧠</span>
            </div>
            <p className="text-slate-500 dark:text-slate-400 font-medium">Loading Skill Twin…</p>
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
            <h2 className="text-lg font-bold text-slate-900 dark:text-white">Unable to Load Skill Twin</h2>
            <p className="text-sm text-slate-600 dark:text-slate-400">{error}</p>
            <div className="flex gap-3 justify-center">
              <button onClick={fetchData} className="px-4 py-2 rounded-xl bg-indigo-600 text-white text-sm font-semibold hover:bg-indigo-700 transition-colors">Try Again</button>
              <Link href="/dashboard" className="px-4 py-2 rounded-xl border border-slate-200 dark:border-white/10 text-slate-700 dark:text-slate-300 text-sm font-semibold hover:bg-slate-50 dark:hover:bg-white/5 transition-colors">Dashboard</Link>
            </div>
          </div>
        </div>
      </AppShell>
    );
  }

  const twin = data?.skill_twin ?? [];

  return (
    <AppShell>
      <div className="space-y-6 animate-fade-in">
        {/* Header */}
        <div className="flex items-center justify-between gap-4 flex-wrap">
          <div>
            <h1 className="text-2xl font-bold text-slate-900 dark:text-white">Dynamic Skill Twin</h1>
            <p className="text-sm text-slate-500 dark:text-slate-400 mt-0.5">Evidence-based snapshot of your observed technical performance</p>
          </div>
          <button
            onClick={handleRecompute}
            disabled={recomputing}
            className="flex items-center gap-2 px-4 py-2 rounded-xl border border-slate-200 dark:border-white/10 bg-white dark:bg-white/5 text-slate-700 dark:text-slate-300 text-sm font-semibold hover:bg-slate-50 dark:hover:bg-white/10 disabled:opacity-40 transition-colors shadow-sm"
          >
            <svg className={`w-4 h-4 ${recomputing ? "animate-spin" : ""}`} fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15" />
            </svg>
            {recomputing ? "Recomputing…" : "Recompute"}
          </button>
        </div>

        {/* Disclaimer */}
        <div className="rounded-xl bg-amber-50 dark:bg-amber-900/15 border border-amber-200 dark:border-amber-900/40 px-5 py-3 text-sm text-amber-800 dark:text-amber-400">
          <strong>Important:</strong> These are observed performance estimates based on a Beta-Bernoulli Bayesian model (α=2, β=2 prior). They are <strong>not</strong> validated mastery scores or interview readiness indicators.
        </div>

        {twin.length === 0 ? (
          <div className="bg-white dark:bg-[#13141a] rounded-2xl border border-slate-200 dark:border-white/5 p-16 text-center shadow-sm space-y-4">
            <div className="text-5xl">🧠</div>
            <h2 className="text-lg font-bold text-slate-900 dark:text-white">No skill data yet</h2>
            <p className="text-slate-500 dark:text-slate-400 text-sm max-w-sm mx-auto">
              Complete a practice session or diagnostic assessment to start building your Skill Twin.
            </p>
            <div className="flex gap-3 justify-center">
              <Link href="/practice" className="px-4 py-2 rounded-xl bg-indigo-600 text-white text-sm font-semibold hover:bg-indigo-700 transition-colors">Start Practice</Link>
              <Link href="/diagnostic" className="px-4 py-2 rounded-xl border border-indigo-200 dark:border-indigo-900/40 text-indigo-600 dark:text-indigo-400 text-sm font-semibold hover:bg-indigo-50 dark:hover:bg-indigo-900/20 transition-colors">Diagnostic Assessment</Link>
            </div>
          </div>
        ) : (
          <>
            <p className="text-sm text-slate-500 dark:text-slate-400">{twin.length} skill{twin.length !== 1 ? "s" : ""} with observed evidence</p>
            <div className="grid grid-cols-1 gap-4">
              {twin.map((entry) => (
                <SkillCard key={entry.skill_id} entry={entry} />
              ))}
            </div>
          </>
        )}
      </div>
    </AppShell>
  );
}
