"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { getDevUserId } from "../../services/devSession";
import {
  getRoles,
  getRoleReadiness,
  Role,
  ReadinessAssessmentResponse,
} from "../../services/api";
import { AppShell } from "../../components/layout/AppShell";
import { ProgressRing } from "../../components/ui/ProgressRing";

const CLASS_CONFIG: Record<string, { label: string; color: string; bg: string; border: string }> = {
  DEMONSTRATED:        { label: "Demonstrated",        color: "text-emerald-700 dark:text-emerald-400", bg: "bg-emerald-50 dark:bg-emerald-900/20",  border: "border-emerald-200 dark:border-emerald-900/40" },
  NEEDS_IMPROVEMENT:   { label: "Needs Improvement",   color: "text-amber-700 dark:text-amber-400",    bg: "bg-amber-50 dark:bg-amber-900/20",       border: "border-amber-200 dark:border-amber-900/40" },
  PREREQUISITE_GAP:    { label: "Prerequisite Gap",    color: "text-rose-700 dark:text-rose-400",      bg: "bg-rose-50 dark:bg-rose-900/20",         border: "border-rose-200 dark:border-rose-900/40" },
  INSUFFICIENT_EVIDENCE:{ label: "Insufficient Evidence", color: "text-slate-600 dark:text-slate-400", bg: "bg-slate-100 dark:bg-white/5",           border: "border-slate-300 dark:border-white/10" },
  NOT_ASSESSED:        { label: "Not Assessed",        color: "text-slate-500 dark:text-slate-500",    bg: "bg-slate-100 dark:bg-white/5",           border: "border-slate-200 dark:border-white/10" },
};

const OVERALL_CONFIG: Record<string, { label: string; color: string; ring: string }> = {
  READY:               { label: "Ready",               color: "text-emerald-700 dark:text-emerald-400", ring: "text-emerald-500" },
  DEVELOPING:          { label: "Developing",          color: "text-amber-700 dark:text-amber-400",    ring: "text-amber-500" },
  PARTIAL_EVIDENCE:    { label: "Partial Evidence",    color: "text-indigo-700 dark:text-indigo-400",  ring: "text-indigo-500" },
  NOT_READY:           { label: "Not Ready",           color: "text-rose-700 dark:text-rose-400",      ring: "text-rose-500" },
  INSUFFICIENT_EVIDENCE:{ label: "Insufficient",       color: "text-slate-600 dark:text-slate-400",    ring: "text-slate-400" },
};

export default function ReadinessPage() {
  const router = useRouter();
  const [roles, setRoles] = useState<Role[]>([]);
  const [selectedRoleId, setSelectedRoleId] = useState<number | null>(null);
  const [readiness, setReadiness] = useState<ReadinessAssessmentResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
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
        if (list.length > 0) setSelectedRoleId(list[0].id);
        else setLoading(false);
      })
      .catch((err) => {
        setError(err instanceof Error ? err.message : "Failed to load roles");
        setLoading(false);
      });
  }, [router]);

  useEffect(() => {
    const uid = getDevUserId();
    if (!uid || !selectedRoleId) return;

    setLoading(true);
    setError(null);
    getRoleReadiness(uid, selectedRoleId)
      .then((data) => {
        setReadiness(data);
        setLoading(false);
      })
      .catch((err) => {
        setError(err instanceof Error ? err.message : "Failed to load readiness assessment");
        setLoading(false);
      });
  }, [selectedRoleId]);

  // Compute overall pct for the ring (use assessed_skill_readiness when available, else evidence coverage)
  const readinessPct = readiness?.assessed_skill_readiness !== null && readiness?.assessed_skill_readiness !== undefined
    ? Math.round(readiness.assessed_skill_readiness * 100)
    : Math.round(readiness?.evidence_coverage_pct ?? 0);
  const cfg = readiness ? (OVERALL_CONFIG[readiness.readiness_status] ?? OVERALL_CONFIG.INSUFFICIENT_EVIDENCE) : null;

  return (
    <AppShell>
      <div className="space-y-6 animate-fade-in">
        {/* Header + Role selector */}
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold text-slate-900 dark:text-white">Role Readiness</h1>
            <p className="text-sm text-slate-500 dark:text-slate-400 mt-0.5">Evidence-based assessment of your interview readiness</p>
          </div>
          <div className="flex items-center gap-2">
            <label className="text-xs font-semibold text-slate-500 dark:text-slate-400 uppercase whitespace-nowrap">Target Role:</label>
            <select
              value={selectedRoleId ?? ""}
              onChange={(e) => setSelectedRoleId(Number(e.target.value))}
              className="px-3.5 py-2 rounded-xl border border-slate-200 dark:border-white/10 bg-white dark:bg-[#13141a] text-sm font-semibold text-slate-800 dark:text-slate-200 focus:outline-none focus:ring-2 focus:ring-indigo-500"
            >
              {roles.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
            </select>
          </div>
        </div>

        {loading ? (
          <div className="bg-white dark:bg-[#13141a] rounded-2xl border border-slate-200 dark:border-white/5 p-12 text-center text-slate-500 dark:text-slate-400 animate-pulse">
            Computing evidence-based readiness assessment…
          </div>
        ) : error ? (
          <div className="bg-rose-50 dark:bg-rose-900/20 border border-rose-200 dark:border-rose-900/40 rounded-2xl p-6 text-rose-700 dark:text-rose-400 text-sm">{error}</div>
        ) : readiness ? (
          <>
            {/* Hero readiness card */}
            <div className="bg-white dark:bg-[#13141a] rounded-2xl border border-slate-200 dark:border-white/5 shadow-sm p-6">
              <div className="flex flex-col sm:flex-row items-center gap-6">
                {/* Big ring */}
                <div className="flex-shrink-0">
                  <ProgressRing
                    value={readinessPct}
                    size={120}
                    strokeWidth={10}
                    colorClass={cfg?.ring ?? "text-indigo-500"}
                  />
                </div>
                <div className="flex-1 space-y-3 text-center sm:text-left">
                  <div>
                    <h2 className="text-xl font-bold text-slate-900 dark:text-white">{readiness.role_name}</h2>
                    <div className="flex flex-wrap items-center justify-center sm:justify-start gap-2 mt-1">
                      <span className={`inline-block text-sm font-bold px-3 py-1 rounded-full ${cfg?.color} bg-slate-100 dark:bg-white/5`}>
                        {cfg?.label ?? readiness.readiness_status}
                      </span>
                      <span className="text-xs font-semibold px-2.5 py-1 rounded-full bg-slate-100 dark:bg-white/5 text-slate-600 dark:text-slate-300">
                        Coverage: {readiness.evidence_coverage_pct.toFixed(0)}%
                      </span>
                      <span className="text-xs font-semibold px-2.5 py-1 rounded-full bg-slate-100 dark:bg-white/5 text-slate-600 dark:text-slate-300">
                        Confidence: {readiness.confidence_level}
                        {readiness.average_uncertainty !== null ? ` (±${(readiness.average_uncertainty * 100).toFixed(1)}%)` : ""}
                      </span>
                      {readiness.assessed_skill_readiness !== null && (
                        <span className="text-xs font-semibold px-2.5 py-1 rounded-full bg-indigo-50 dark:bg-indigo-900/30 text-indigo-700 dark:text-indigo-300">
                          Assessed Readiness: {Math.round(readiness.assessed_skill_readiness * 100)}%
                        </span>
                      )}
                    </div>
                  </div>
                  {/* Counts row */}
                  <div className="flex flex-wrap gap-4 text-xs font-medium text-slate-600 dark:text-slate-400">
                    <span>✅ Demonstrated: <strong className="text-emerald-600 dark:text-emerald-400">{readiness.demonstrated_count}</strong></span>
                    <span>⚠️ Needs Work: <strong className="text-amber-600 dark:text-amber-400">{readiness.needs_improvement_count}</strong></span>
                    <span>🔴 Prereq Gaps: <strong className="text-rose-600 dark:text-rose-400">{readiness.prerequisite_gap_count}</strong></span>
                    <span>🔍 Insufficient: <strong>{readiness.insufficient_evidence_count}</strong></span>
                    <span>⬜ Not Assessed: <strong>{readiness.not_assessed_count}</strong></span>
                  </div>
                  {readiness.explanations && readiness.explanations.length > 0 && (
                    <ul className="text-xs text-slate-600 dark:text-slate-300 space-y-1 pt-1">
                      {readiness.explanations.map((exp, i) => (
                        <li key={i}>• {exp}</li>
                      ))}
                    </ul>
                  )}
                  <p className="text-xs text-slate-400 dark:text-slate-500 italic">{readiness.methodology_disclaimer}</p>
                </div>
              </div>
            </div>

            {/* Skill breakdown */}
            <div className="bg-white dark:bg-[#13141a] rounded-2xl border border-slate-200 dark:border-white/5 shadow-sm p-6 space-y-4">
              <h2 className="font-bold text-slate-900 dark:text-white">Skill Breakdown</h2>
              <div className="space-y-3">
                {readiness.skill_breakdown.map((item) => {
                  const classCfg = CLASS_CONFIG[item.classification] ?? CLASS_CONFIG.NOT_ASSESSED;
                  const pct = item.knowledge_estimate !== null ? Math.round(item.knowledge_estimate * 100) : null;
                  return (
                    <div key={item.skill_id} className={`p-4 rounded-xl border ${classCfg.bg} ${classCfg.border} space-y-2`}>
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex items-center gap-2 flex-wrap">
                          <span className="font-bold text-slate-900 dark:text-white text-sm">{item.skill_name}</span>
                          <span className={`text-xs font-bold px-2.5 py-0.5 rounded-full border ${classCfg.bg} ${classCfg.border} ${classCfg.color}`}>
                            {classCfg.label}
                          </span>
                          {item.resume_detected && (
                            <span className="text-xs px-2 py-0.5 rounded bg-indigo-50 dark:bg-indigo-900/30 text-indigo-700 dark:text-indigo-400 border border-indigo-200 dark:border-indigo-900/40">📄 Resume</span>
                          )}
                        </div>
                        <div className="text-xs text-slate-500 dark:text-slate-400 flex items-center gap-3">
                          <span>Target: {(item.required_level * 100).toFixed(0)}%</span>
                          <span>Mastery: <strong className={classCfg.color}>{pct !== null ? `${pct}%` : "N/A"}</strong></span>
                          <span>Obs: {item.observed_responses}</span>
                          {item.coding_attempts > 0 && <span>Code: {item.coding_accepted}/{item.coding_attempts}</span>}
                        </div>
                      </div>
                      {pct !== null && (
                        <div className="h-1.5 rounded-full bg-slate-200 dark:bg-white/10 overflow-hidden">
                          <div
                            className={`h-full rounded-full transition-all ${item.classification === "DEMONSTRATED" ? "bg-emerald-500" : item.classification === "NEEDS_IMPROVEMENT" ? "bg-amber-500" : "bg-rose-500"}`}
                            style={{ width: `${pct}%` }}
                          />
                        </div>
                      )}
                      <p className="text-xs text-slate-600 dark:text-slate-400">{item.explanation}</p>
                      {item.prerequisite_gaps && item.prerequisite_gaps.length > 0 && (
                        <div className="pt-1 flex flex-wrap gap-1.5">
                          {item.prerequisite_gaps.map((pg) => (
                            <span key={pg.prerequisite_skill_id} className="text-[11px] font-medium px-2 py-0.5 rounded bg-rose-100 dark:bg-rose-900/40 text-rose-700 dark:text-rose-300">
                              Prereq Gap: {pg.prerequisite_skill_name} ({pg.knowledge_estimate !== null ? `${Math.round(pg.knowledge_estimate * 100)}%` : "N/A"})
                            </span>
                          ))}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>

            {/* Supporting signals + Recommended Actions */}
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              <div className="bg-white dark:bg-[#13141a] rounded-2xl border border-slate-200 dark:border-white/5 shadow-sm p-6 space-y-4">
                <h3 className="font-bold text-slate-900 dark:text-white">Supporting Signals</h3>
                <div className="space-y-3">
                  <div className="p-4 rounded-xl bg-slate-50 dark:bg-white/5 border border-slate-200 dark:border-white/5 text-xs space-y-1">
                    <p className="font-bold text-slate-800 dark:text-slate-200">🎙 Mock Interview Signal</p>
                    <p className="text-slate-600 dark:text-slate-400">
                      {readiness.mock_interview_signal.completed_interviews} completed
                      {readiness.mock_interview_signal.average_score_percentage !== null
                        ? ` · Avg Score: ${readiness.mock_interview_signal.average_score_percentage}%`
                        : ""}
                    </p>
                    <p className="text-slate-400 dark:text-slate-500 italic">{readiness.mock_interview_signal.note}</p>
                  </div>
                  <div className="p-4 rounded-xl bg-slate-50 dark:bg-white/5 border border-slate-200 dark:border-white/5 text-xs space-y-1">
                    <p className="font-bold text-slate-800 dark:text-slate-200">🔄 Reassessment History</p>
                    <p className="text-slate-600 dark:text-slate-400">
                      {readiness.reassessment_signal.total_attempts} attempts
                      {readiness.reassessment_signal.latest_outcome ? ` · Latest: ${readiness.reassessment_signal.latest_outcome}` : ""}
                    </p>
                  </div>
                </div>
              </div>

              <div className="bg-white dark:bg-[#13141a] rounded-2xl border border-slate-200 dark:border-white/5 shadow-sm p-6 space-y-4">
                <h3 className="font-bold text-slate-900 dark:text-white">Recommended Actions</h3>
                <div className="space-y-3">
                  {readiness.recommended_actions.map((act, idx) => (
                    <Link
                      key={idx}
                      href={act.route}
                      className="block p-4 rounded-xl border border-slate-200 dark:border-white/5 hover:border-indigo-400 dark:hover:border-indigo-600 bg-slate-50 dark:bg-white/5 hover:bg-indigo-50 dark:hover:bg-indigo-900/20 transition-all"
                    >
                      <p className="text-sm font-bold text-indigo-700 dark:text-indigo-400">{act.title} →</p>
                      <p className="text-xs text-slate-600 dark:text-slate-400 mt-0.5">{act.description}</p>
                    </Link>
                  ))}
                </div>
              </div>
            </div>
          </>
        ) : null}
      </div>
    </AppShell>
  );
}
