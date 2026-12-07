"use client";

import { useState, useEffect, useMemo, Suspense } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import Link from "next/link";
import { getDevUserId } from "../../services/devSession";
import {
  getSkills,
  Skill,
  getRootCauseAnalysis,
  RootCauseAnalysisResponse,
  FoundationalGapCandidate,
  PrerequisiteEvaluation,
} from "../../services/api";
import { AppShell } from "../../components/layout/AppShell";

function StatusBadge({ status }: { status: string }) {
  if (status.includes("LOW"))
    return <span className="inline-block text-xs font-bold px-2.5 py-0.5 rounded-full bg-rose-100 dark:bg-rose-900/30 text-rose-700 dark:text-rose-400 uppercase tracking-wide">Low Performance</span>;
  if (status.includes("ADEQUATE"))
    return <span className="inline-block text-xs font-bold px-2.5 py-0.5 rounded-full bg-emerald-100 dark:bg-emerald-900/30 text-emerald-700 dark:text-emerald-400 uppercase tracking-wide">Adequate</span>;
  if (status.includes("INSUFFICIENT"))
    return <span className="inline-block text-xs font-bold px-2.5 py-0.5 rounded-full bg-amber-100 dark:bg-amber-900/30 text-amber-700 dark:text-amber-400 uppercase tracking-wide">Insufficient Evidence</span>;
  if (status.includes("HIGH_UNCERTAINTY"))
    return <span className="inline-block text-xs font-bold px-2.5 py-0.5 rounded-full bg-violet-100 dark:bg-violet-900/30 text-violet-700 dark:text-violet-400 uppercase tracking-wide">High Uncertainty</span>;
  return <span className="inline-block text-xs font-bold px-2.5 py-0.5 rounded-full bg-slate-100 dark:bg-white/10 text-slate-700 dark:text-slate-400 uppercase tracking-wide">Moderate</span>;
}

function PrereqStatusBadge({ status }: { status: string }) {
  if (status === "POSSIBLE_FOUNDATIONAL_GAP")
    return <span className="inline-block text-xs font-bold px-2.5 py-0.5 rounded-full bg-rose-600 text-white uppercase tracking-wide animate-pulse">⚠ Foundational Gap</span>;
  if (status === "ADEQUATE_PREREQUISITE")
    return <span className="inline-block text-xs font-bold px-2.5 py-0.5 rounded-full bg-emerald-100 dark:bg-emerald-900/30 text-emerald-700 dark:text-emerald-400 uppercase tracking-wide">✓ Adequate</span>;
  if (status === "INSUFFICIENT_EVIDENCE")
    return <span className="inline-block text-xs font-bold px-2.5 py-0.5 rounded-full bg-amber-100 dark:bg-amber-900/30 text-amber-700 dark:text-amber-400 uppercase tracking-wide">Insufficient Evidence</span>;
  if (status === "HIGH_UNCERTAINTY")
    return <span className="inline-block text-xs font-bold px-2.5 py-0.5 rounded-full bg-violet-100 dark:bg-violet-900/30 text-violet-700 dark:text-violet-400 uppercase tracking-wide">High Uncertainty</span>;
  return <span className="inline-block text-xs font-bold px-2.5 py-0.5 rounded-full bg-slate-100 dark:bg-white/10 text-slate-700 dark:text-slate-400 uppercase tracking-wide">Moderate</span>;
}

function PathVisualizer({ path }: { path: { skill_id: number; skill_name: string }[] }) {
  return (
    <div className="flex items-center flex-wrap gap-1.5 py-1">
      {path.map((node, i) => (
        <span key={`node-${node.skill_id}-${i}`} className="flex items-center gap-1.5">
          <span className={`px-2.5 py-1 rounded-md text-xs font-semibold ${
            i === 0 ? "bg-rose-100 dark:bg-rose-900/30 text-rose-800 dark:text-rose-300 border border-rose-200 dark:border-rose-900/40"
            : i === path.length - 1 ? "bg-indigo-100 dark:bg-indigo-900/30 text-indigo-800 dark:text-indigo-300 border border-indigo-200 dark:border-indigo-900/40"
            : "bg-slate-100 dark:bg-white/10 text-slate-700 dark:text-slate-300 border border-slate-200 dark:border-white/10"
          }`}>{node.skill_name}</span>
          {i < path.length - 1 && <span className="text-slate-400 dark:text-slate-500 font-bold text-xs">→</span>}
        </span>
      ))}
    </div>
  );
}

function GapCard({ gap, targetSkillId }: { gap: FoundationalGapCandidate; targetSkillId: number }) {
  return (
    <div className="border border-rose-200 dark:border-rose-900/40 rounded-xl p-5 bg-rose-50/50 dark:bg-rose-900/10 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <span className="text-lg">🚨</span>
          <span className="font-bold text-slate-900 dark:text-white">{gap.skill_name}</span>
          <span className="text-xs text-slate-400 dark:text-slate-500">({gap.category})</span>
        </div>
        <PrereqStatusBadge status="POSSIBLE_FOUNDATIONAL_GAP" />
      </div>

      <p className="text-sm text-slate-700 dark:text-slate-300 leading-relaxed">{gap.explanation}</p>

      <div className="flex flex-wrap gap-2 items-center">
        {gap.path && gap.path.length > 0 && (
          <div className="w-full">
            <span className="text-xs font-semibold text-slate-500 dark:text-slate-400 uppercase tracking-wide block mb-1">Dependency Path:</span>
            <PathVisualizer path={gap.path} />
          </div>
        )}
        <div className="text-xs text-slate-500 dark:text-slate-400 flex gap-3">
          <span>Knowledge: <strong>{gap.knowledge_estimate !== null ? `${Math.round(gap.knowledge_estimate * 100)}%` : "—"}</strong></span>
          <span>Responses: <strong>{gap.observed_response_count}</strong></span>
          <span>α={gap.alpha.toFixed(1)}, β={gap.beta.toFixed(1)}</span>
        </div>
      </div>

      <div className="flex items-center gap-3 pt-1">
        <Link href={`/remediation?skill_id=${targetSkillId}`} className="px-3 py-1.5 rounded-lg bg-indigo-600 text-white hover:bg-indigo-700 font-semibold text-xs transition-colors shadow-sm">
          Create Remediation Plan →
        </Link>
        <Link href={`/practice?skill_id=${gap.skill_id}`} className="px-3 py-1.5 rounded-lg bg-indigo-50 dark:bg-indigo-900/20 text-indigo-700 dark:text-indigo-400 hover:bg-indigo-100 dark:hover:bg-indigo-900/30 font-semibold text-xs transition-colors">
          Practice {gap.skill_name} →
        </Link>
      </div>
    </div>
  );
}

function EvalRow({ p }: { p: PrerequisiteEvaluation }) {
  return (
    <div className="py-4 space-y-2 border-b border-slate-100 dark:border-white/5 last:border-0">
      <div className="flex items-center justify-between flex-wrap gap-2">
        <div className="flex items-center gap-2">
          <span className="font-bold text-sm text-slate-800 dark:text-slate-200">{p.skill_name}</span>
          <span className="text-xs text-slate-400 dark:text-slate-500">({p.category})</span>
        </div>
        <PrereqStatusBadge status={p.classification} />
      </div>
      <p className="text-xs text-slate-600 dark:text-slate-400 leading-relaxed">{p.explanation}</p>
      <div className="flex items-center gap-4 text-[11px] text-slate-400 dark:text-slate-500">
        <span>Estimate: <strong>{p.knowledge_estimate !== null ? `${Math.round(p.knowledge_estimate * 100)}%` : "—"}</strong></span>
        <span>Responses: <strong>{p.observed_response_count}</strong></span>
        <span>Path: {p.path_string}</span>
      </div>
    </div>
  );
}

function RootCauseContent() {
  const router = useRouter();
  const searchParams = useSearchParams();

  const [skills, setSkills] = useState<Skill[]>([]);
  const [selectedSkillId, setSelectedSkillId] = useState<number | null>(null);
  const [report, setReport] = useState<RootCauseAnalysisResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const userId = getDevUserId();
    if (!userId) { router.replace("/onboarding"); return; }

    getSkills()
      .then((data) => {
        setSkills(data);
        const querySkillId = searchParams.get("skill_id");
        if (querySkillId) {
          const parsed = parseInt(querySkillId, 10);
          if (!isNaN(parsed) && data.some((s) => s.id === parsed)) setSelectedSkillId(parsed);
        } else if (data.length > 0) {
          setSelectedSkillId(data[0].id);
        }
      })
      .catch(() => setSkills([]));
  }, [router, searchParams]);

  useEffect(() => {
    if (!selectedSkillId) return;
    const userId = getDevUserId();
    if (!userId) return;

    let cancelled = false;
    setLoading(true);
    setError(null);
    getRootCauseAnalysis(selectedSkillId, userId)
      .then((data) => {
        if (!cancelled) {
          setReport(data);
          setLoading(false);
        }
      })
      .catch((e) => {
        if (!cancelled) {
          setError(e.message);
          setLoading(false);
        }
      });

    return () => {
      cancelled = true;
    };
  }, [selectedSkillId]);

  const selectedSkill = useMemo(() => skills.find((s) => s.id === selectedSkillId), [skills, selectedSkillId]);

  return (
    <AppShell>
      <div className="space-y-6 animate-fade-in">
        {/* Header */}
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold text-slate-900 dark:text-white">Root Cause Analysis</h1>
            <p className="text-sm text-slate-500 dark:text-slate-400 mt-0.5">Identify foundational knowledge gaps causing skill underperformance</p>
          </div>
          <div className="flex items-center gap-2">
            <label className="text-xs font-semibold text-slate-500 dark:text-slate-400 uppercase whitespace-nowrap">Target Skill:</label>
            <select
              value={selectedSkillId ?? ""}
              onChange={(e) => setSelectedSkillId(Number(e.target.value))}
              className="px-3.5 py-2 rounded-xl border border-slate-200 dark:border-white/10 bg-white dark:bg-[#13141a] text-sm font-semibold text-slate-800 dark:text-slate-200 focus:outline-none focus:ring-2 focus:ring-indigo-500"
            >
              {skills.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
            </select>
          </div>
        </div>

        {loading && (
          <div className="bg-white dark:bg-[#13141a] rounded-2xl border border-slate-200 dark:border-white/5 p-12 text-center text-slate-500 dark:text-slate-400 animate-pulse">
            Analyzing prerequisite chain for {selectedSkill?.name}…
          </div>
        )}

        {error && (
          <div className="bg-rose-50 dark:bg-rose-900/20 border border-rose-200 dark:border-rose-900/40 rounded-2xl p-6 text-rose-700 dark:text-rose-400 text-sm">{error}</div>
        )}

        {report && !loading && (
          <div className="space-y-6">
            {/* Target skill summary */}
            <div className="bg-white dark:bg-[#13141a] rounded-2xl border border-slate-200 dark:border-white/5 shadow-sm p-6 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h2 className="text-lg font-bold text-slate-900 dark:text-white">{report.target_skill.skill_name}</h2>
                  <p className="text-xs text-slate-400 dark:text-slate-500">{report.target_skill.category || "Skill"} · {report.strict_ancestor_count} strict prerequisite(s)</p>
                </div>
                <StatusBadge status={report.target_skill.classification} />
              </div>
              <p className="text-sm text-slate-700 dark:text-slate-300 leading-relaxed">{report.target_skill.status_note}</p>
              <div className="p-3.5 rounded-xl bg-slate-50 dark:bg-white/5 border border-slate-100 dark:border-white/5 text-xs text-slate-700 dark:text-slate-300 leading-relaxed">
                <span className="font-bold text-slate-900 dark:text-white mr-1">Analysis Summary:</span>
                {report.summary}
              </div>
              <div className="flex flex-wrap gap-4 text-xs text-slate-500 dark:text-slate-400">
                <span>Knowledge: <strong>{report.target_skill.knowledge_estimate !== null ? `${Math.round(report.target_skill.knowledge_estimate * 100)}%` : "—"}</strong></span>
                <span>Uncertainty: <strong>{report.target_skill.uncertainty !== null ? `±${(report.target_skill.uncertainty * 100).toFixed(1)}%` : "—"}</strong></span>
                <span>Responses: <strong>{report.target_skill.observed_response_count}</strong> ({report.target_skill.correct_count}✓ / {report.target_skill.incorrect_count}✗)</span>
                <span>α={report.target_skill.alpha.toFixed(1)}, β={report.target_skill.beta.toFixed(1)}</span>
              </div>
            </div>

            {/* Foundational Gaps */}
            {report.possible_foundational_gaps.length > 0 && (
              <div className="space-y-4">
                <h2 className="font-bold text-slate-900 dark:text-white flex items-center gap-2">
                  <span className="text-rose-500">🚨</span> Foundational Gaps ({report.possible_foundational_gaps.length})
                </h2>
                {report.possible_foundational_gaps.map((gap) => (
                  <GapCard key={`gap-${gap.skill_id}`} gap={gap} targetSkillId={report.target_skill.skill_id} />
                ))}
              </div>
            )}

            {report.possible_foundational_gaps.length === 0 && report.strict_ancestor_count === 0 && (
              <div className="bg-slate-50 dark:bg-white/5 border border-slate-200 dark:border-white/10 rounded-2xl p-6 text-center space-y-2">
                <div className="text-2xl">🌱</div>
                <p className="font-semibold text-slate-800 dark:text-slate-200">No Strict Prerequisites</p>
                <p className="text-xs text-slate-600 dark:text-slate-400 max-w-xl mx-auto">
                  {report.target_skill.skill_name} is a foundational skill with no strict prerequisite ancestors in the curriculum dependency graph.
                </p>
              </div>
            )}

            {report.possible_foundational_gaps.length === 0 && report.strict_ancestor_count > 0 && report.overall_status === "INSUFFICIENT_DATA" && (
              <div className="bg-amber-50 dark:bg-amber-900/15 border border-amber-200 dark:border-amber-900/30 rounded-2xl p-6 text-center space-y-3">
                <div className="text-2xl">📊</div>
                <p className="font-semibold text-amber-900 dark:text-amber-300">Insufficient Baseline Evidence on {report.target_skill.skill_name}</p>
                <p className="text-xs text-amber-800 dark:text-amber-400 max-w-xl mx-auto">{report.summary}</p>
                <div>
                  <Link
                    href={`/practice?skill_id=${report.target_skill.skill_id}`}
                    className="inline-block px-4 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold transition-colors"
                  >
                    Practice {report.target_skill.skill_name} →
                  </Link>
                </div>
              </div>
            )}

            {report.possible_foundational_gaps.length === 0 && report.strict_ancestor_count > 0 && report.overall_status !== "INSUFFICIENT_DATA" && (
              <div className="bg-emerald-50 dark:bg-emerald-900/15 border border-emerald-200 dark:border-emerald-900/30 rounded-2xl p-6 text-center space-y-2">
                <div className="text-3xl">✅</div>
                <p className="font-semibold text-emerald-800 dark:text-emerald-400">No foundational gaps identified</p>
                <p className="text-xs text-emerald-700 dark:text-emerald-500 max-w-xl mx-auto">{report.summary}</p>
              </div>
            )}

            {/* All Evaluated Prerequisites */}
            {report.prerequisites_evaluated.length > 0 && (
              <div className="bg-white dark:bg-[#13141a] rounded-2xl border border-slate-200 dark:border-white/5 shadow-sm p-6 space-y-4">
                <h2 className="font-bold text-slate-900 dark:text-white">All Evaluated Prerequisites ({report.prerequisites_evaluated.length})</h2>
                <div>
                  {report.prerequisites_evaluated.map((p) => <EvalRow key={`eval-${p.skill_id}`} p={p} />)}
                </div>
              </div>
            )}

            {/* Methodology disclaimer */}
            <div className="rounded-2xl border border-slate-200 dark:border-white/5 bg-slate-50 dark:bg-white/5 p-5 text-xs text-slate-600 dark:text-slate-400 space-y-2">
              <h3 className="font-bold text-slate-800 dark:text-slate-200 uppercase tracking-wide text-xs">Methodology & Limitations</h3>
              <p className="leading-relaxed">{report.disclaimer}</p>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 pt-2 border-t border-slate-200 dark:border-white/10 font-medium text-slate-700 dark:text-slate-300">
                <div>Min Responses: {report.thresholds.min_responses}</div>
                <div>Low: &lt; {Math.round(report.thresholds.low_knowledge_threshold * 100)}%</div>
                <div>Adequate: ≥ {Math.round(report.thresholds.adequate_knowledge_threshold * 100)}%</div>
                <div>Max Uncertainty: ± {Math.round(report.thresholds.max_uncertainty * 100)}%</div>
              </div>
            </div>
          </div>
        )}
      </div>
    </AppShell>
  );
}

export default function RootCausePage() {
  return (
    <Suspense fallback={
      <AppShell>
        <div className="flex items-center justify-center min-h-[60vh]">
          <p className="text-slate-500 dark:text-slate-400 animate-pulse">Loading Root Cause Analysis…</p>
        </div>
      </AppShell>
    }>
      <RootCauseContent />
    </Suspense>
  );
}
