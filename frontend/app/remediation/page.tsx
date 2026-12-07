"use client";

import { useState, useEffect, useMemo, Suspense } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import Link from "next/link";
import { getDevUserId } from "../../services/devSession";
import {
  getSkills,
  Skill,
  createRemediationPlan,
  getRemediationPlans,
  getRemediationPlan,
  updateActivityStatus,
  updatePlanStatus,
  RemediationPlan,
  RemediationPlanListItem,
  RemediationActivity,
} from "../../services/api";
import { AppShell } from "../../components/layout/AppShell";

function PriorityBadge({ priority }: { priority: string }) {
  if (priority === "HIGH") return <span className="inline-block text-xs font-bold px-2.5 py-0.5 rounded-full bg-rose-100 dark:bg-rose-900/30 text-rose-700 dark:text-rose-400 uppercase">High Priority</span>;
  if (priority === "MEDIUM") return <span className="inline-block text-xs font-bold px-2.5 py-0.5 rounded-full bg-amber-100 dark:bg-amber-900/30 text-amber-700 dark:text-amber-400 uppercase">Medium Priority</span>;
  return <span className="inline-block text-xs font-bold px-2.5 py-0.5 rounded-full bg-slate-100 dark:bg-white/10 text-slate-700 dark:text-slate-400 uppercase">Low Priority</span>;
}

function ActivityTypeBadge({ type }: { type: string }) {
  const config: Record<string, { bg: string; text: string; icon: string }> = {
    CONCEPT_REVIEW:    { bg: "bg-blue-50 dark:bg-blue-900/20 border-blue-200 dark:border-blue-900/30",   text: "text-blue-700 dark:text-blue-400",   icon: "📖" },
    GUIDED_PRACTICE:   { bg: "bg-purple-50 dark:bg-purple-900/20 border-purple-200 dark:border-purple-900/30", text: "text-purple-700 dark:text-purple-400", icon: "🛠" },
    QUESTION_PRACTICE: { bg: "bg-emerald-50 dark:bg-emerald-900/20 border-emerald-200 dark:border-emerald-900/30", text: "text-emerald-700 dark:text-emerald-400", icon: "✏" },
    REVISION:          { bg: "bg-slate-50 dark:bg-white/5 border-slate-200 dark:border-white/10",        text: "text-slate-700 dark:text-slate-400",   icon: "🔄" },
  };
  const c = config[type] || config.REVISION;
  return (
    <span className={`inline-flex items-center gap-1 text-xs font-semibold px-2 py-0.5 rounded-md border ${c.bg} ${c.text}`}>
      <span>{c.icon}</span><span>{type.replace(/_/g, " ")}</span>
    </span>
  );
}

function ActivityStatusBadge({ status }: { status: string }) {
  if (status === "COMPLETED") return <span className="inline-block text-xs font-bold px-2 py-0.5 rounded-full bg-emerald-100 dark:bg-emerald-900/30 text-emerald-800 dark:text-emerald-400">✓ Completed</span>;
  if (status === "IN_PROGRESS") return <span className="inline-block text-xs font-bold px-2 py-0.5 rounded-full bg-indigo-100 dark:bg-indigo-900/30 text-indigo-700 dark:text-indigo-400 animate-pulse">⏳ In Progress</span>;
  if (status === "SKIPPED") return <span className="inline-block text-xs font-bold px-2 py-0.5 rounded-full bg-slate-100 dark:bg-white/10 text-slate-500 dark:text-slate-400">Skipped</span>;
  return <span className="inline-block text-xs font-bold px-2 py-0.5 rounded-full bg-slate-100 dark:bg-white/10 text-slate-600 dark:text-slate-400">Not Started</span>;
}

function PlanStatusBadge({ status }: { status: string }) {
  if (status === "COMPLETED") return <span className="text-xs font-bold px-3 py-1 rounded-full bg-emerald-100 dark:bg-emerald-900/30 text-emerald-800 dark:text-emerald-400 uppercase">Plan Completed</span>;
  if (status === "IN_PROGRESS") return <span className="text-xs font-bold px-3 py-1 rounded-full bg-indigo-100 dark:bg-indigo-900/30 text-indigo-700 dark:text-indigo-400 uppercase">In Progress</span>;
  if (status === "ABANDONED") return <span className="text-xs font-bold px-3 py-1 rounded-full bg-rose-100 dark:bg-rose-900/30 text-rose-700 dark:text-rose-400 uppercase">Abandoned</span>;
  return <span className="text-xs font-bold px-3 py-1 rounded-full bg-slate-100 dark:bg-white/10 text-slate-700 dark:text-slate-300 uppercase">Not Started</span>;
}

function RemediationContent() {
  const router = useRouter();
  const searchParams = useSearchParams();

  const [skills, setSkills] = useState<Skill[]>([]);
  const [selectedSkillId, setSelectedSkillId] = useState<number | null>(null);
  const [plans, setPlans] = useState<RemediationPlanListItem[]>([]);
  const [currentPlan, setCurrentPlan] = useState<RemediationPlan | null>(null);
  const [loading, setLoading] = useState(false);
  const [generating, setGenerating] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const userId = getDevUserId();
    if (!userId) { router.replace("/onboarding"); return; }

    Promise.all([getSkills(), getRemediationPlans(userId)])
      .then(([skillsData, plansData]) => {
        setSkills(skillsData);
        setPlans(plansData);

        const querySkillId = searchParams.get("skill_id");
        const queryPlanId = searchParams.get("plan_id");

        if (queryPlanId) {
          const pid = parseInt(queryPlanId, 10);
          const found = plansData.find((p) => p.id === pid);
          if (found) loadPlan(found.id, userId);
        } else if (querySkillId) {
          const parsed = parseInt(querySkillId, 10);
          if (!isNaN(parsed) && skillsData.some((s) => s.id === parsed)) setSelectedSkillId(parsed);
        } else if (skillsData.length > 0) {
          setSelectedSkillId(skillsData[0].id);
        }
      })
      .catch((e) => setError(e.message));
  }, [router, searchParams]);

  const loadPlan = async (planId: number, userId: number) => {
    setLoading(true);
    try {
      const plan = await getRemediationPlan(planId, userId);
      setCurrentPlan(plan);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Failed to load plan");
    } finally {
      setLoading(false);
    }
  };

  const handleGenerate = async () => {
    if (!selectedSkillId) return;
    const userId = getDevUserId();
    if (!userId) return;
    setGenerating(true);
    setError(null);
    try {
      const plan = await createRemediationPlan(userId, selectedSkillId);
      setCurrentPlan(plan);
      const updatedPlans = await getRemediationPlans(userId);
      setPlans(updatedPlans);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Failed to generate plan");
    } finally {
      setGenerating(false);
    }
  };

  const handleActivityStatusChange = async (activityId: number, newStatus: string) => {
    const userId = getDevUserId();
    if (!userId || !currentPlan) return;
    try {
      await updateActivityStatus(activityId, newStatus, userId);
      const refreshed = await getRemediationPlan(currentPlan.id, userId);
      setCurrentPlan(refreshed);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Update failed");
    }
  };

  const handlePlanStatusChange = async (newStatus: string) => {
    const userId = getDevUserId();
    if (!userId || !currentPlan) return;
    try {
      await updatePlanStatus(currentPlan.id, newStatus, userId);
      const refreshed = await getRemediationPlan(currentPlan.id, userId);
      setCurrentPlan(refreshed);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Update failed");
    }
  };

  // Group activities by skill
  const groupedActivities = useMemo(() => {
    if (!currentPlan) return [];
    const map = new Map<string, { skillName: string; activities: RemediationActivity[] }>();
    for (const act of currentPlan.activities) {
      const key = act.skill_name ?? "General";
      if (!map.has(key)) map.set(key, { skillName: key, activities: [] });
      map.get(key)!.activities.push(act);
    }
    return Array.from(map.values());
  }, [currentPlan]);

  const completedCount = currentPlan?.activities.filter((a) => a.status === "COMPLETED").length ?? 0;
  const totalCount = currentPlan?.activities.length ?? 0;
  const progressPct = totalCount > 0 ? Math.round((completedCount / totalCount) * 100) : 0;

  return (
    <AppShell>
      <div className="space-y-6 animate-fade-in">
        {/* Header */}
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold text-slate-900 dark:text-white">Remediation Engine</h1>
            <p className="text-sm text-slate-500 dark:text-slate-400 mt-0.5">Generate and track your personalized learning plan</p>
          </div>
        </div>

        {error && (
          <div className="bg-rose-50 dark:bg-rose-900/20 border border-rose-200 dark:border-rose-900/40 rounded-xl p-4 text-rose-700 dark:text-rose-400 text-sm">{error}</div>
        )}

        {/* Skill selector + generate */}
        <div className="bg-white dark:bg-[#13141a] rounded-2xl border border-slate-200 dark:border-white/5 shadow-sm p-5 flex flex-wrap items-center gap-4">
          <div className="flex-1 min-w-48 space-y-1">
            <label className="text-xs font-semibold text-slate-500 dark:text-slate-400 uppercase">Target Skill</label>
            <select
              value={selectedSkillId ?? ""}
              onChange={(e) => { setSelectedSkillId(Number(e.target.value)); setCurrentPlan(null); }}
              className="w-full px-3.5 py-2 rounded-xl border border-slate-200 dark:border-white/10 bg-white dark:bg-[#1a1b22] text-sm font-semibold text-slate-800 dark:text-slate-200 focus:outline-none focus:ring-2 focus:ring-indigo-500"
            >
              {skills.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
            </select>
          </div>
          <button
            onClick={handleGenerate}
            disabled={generating || !selectedSkillId}
            className="px-5 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white font-bold text-sm shadow-md shadow-indigo-500/20 disabled:opacity-50 transition-all"
          >
            {generating ? "Generating…" : "Generate Remediation Plan"}
          </button>

          {/* Past plans */}
          {plans.length > 0 && (
            <div className="w-full border-t border-slate-100 dark:border-white/5 pt-3">
              <p className="text-xs font-semibold text-slate-500 dark:text-slate-400 uppercase mb-2">Past Plans</p>
              <div className="flex flex-wrap gap-2">
                {plans.map((p) => (
                  <button
                    key={p.id}
                    onClick={() => { const userId = getDevUserId(); if (userId) loadPlan(p.id, userId); }}
                    className={`text-xs font-semibold px-3 py-1.5 rounded-lg border transition-colors ${
                      currentPlan?.id === p.id
                        ? "bg-indigo-50 dark:bg-indigo-900/30 border-indigo-500 text-indigo-700 dark:text-indigo-400"
                        : "bg-white dark:bg-white/5 border-slate-200 dark:border-white/10 text-slate-700 dark:text-slate-300 hover:border-indigo-300 dark:hover:border-indigo-700"
                    }`}
                  >
                    Plan #{p.id} – {p.target_skill_name}
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>

        {loading && (
          <div className="bg-white dark:bg-[#13141a] rounded-2xl border border-slate-200 dark:border-white/5 p-12 text-center text-slate-500 dark:text-slate-400 animate-pulse">Loading remediation plan…</div>
        )}

        {currentPlan && !loading && (
          <div className="space-y-5">
            {/* Plan summary */}
            <div className="bg-white dark:bg-[#13141a] rounded-2xl border border-slate-200 dark:border-white/5 shadow-sm p-6 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h2 className="text-lg font-bold text-slate-900 dark:text-white">Plan for: {currentPlan.target_skill_name}</h2>
                  <div className="flex items-center gap-3 mt-1">
                    <PlanStatusBadge status={currentPlan.status} />
                    {currentPlan.target_evidence_status && (
                      <PriorityBadge priority={currentPlan.target_evidence_status} />
                    )}
                  </div>
                </div>
                <div className="text-right">
                  <p className="text-2xl font-bold text-indigo-600">{progressPct}%</p>
                  <p className="text-xs text-slate-400 dark:text-slate-500">{completedCount}/{totalCount} complete</p>
                </div>
              </div>

              {/* Progress bar */}
              <div className="h-2 rounded-full bg-slate-100 dark:bg-white/10 overflow-hidden">
                <div className="h-full rounded-full bg-indigo-600 transition-all duration-500" style={{ width: `${progressPct}%` }} />
              </div>

              {currentPlan.target_diagnostic_message && (
                <p className="text-sm text-slate-600 dark:text-slate-400 leading-relaxed">{currentPlan.target_diagnostic_message}</p>
              )}

              {currentPlan.status === "NOT_STARTED" && (
                <button onClick={() => handlePlanStatusChange("IN_PROGRESS")} className="px-4 py-2 rounded-lg bg-indigo-600 text-white text-xs font-semibold hover:bg-indigo-700 transition-colors">
                  Start Plan →
                </button>
              )}
              {currentPlan.status === "IN_PROGRESS" && (
                <div className="flex gap-2">
                  <button onClick={() => handlePlanStatusChange("COMPLETED")} className="px-4 py-2 rounded-lg bg-emerald-600 text-white text-xs font-semibold hover:bg-emerald-700 transition-colors">Mark Completed</button>
                  <button onClick={() => handlePlanStatusChange("ABANDONED")} className="px-4 py-2 rounded-lg bg-slate-100 dark:bg-white/10 text-slate-600 dark:text-slate-400 text-xs font-semibold hover:bg-slate-200 dark:hover:bg-white/15 transition-colors">Abandon</button>
                </div>
              )}
            </div>

            {/* Activities grouped by skill */}
            {groupedActivities.map((group) => (
              <div key={group.skillName} className="bg-white dark:bg-[#13141a] rounded-2xl border border-slate-200 dark:border-white/5 shadow-sm p-6 space-y-4">
                <h3 className="font-bold text-slate-900 dark:text-white">{group.skillName}</h3>
                <div className="divide-y divide-slate-100 dark:divide-white/5">
                  {group.activities.map((act) => (
                    <div key={`act-${act.id}`} className={`py-4 flex items-start justify-between gap-4 flex-wrap ${act.status === "COMPLETED" ? "opacity-70" : ""}`}>
                      <div className="flex-1 space-y-1.5">
                        <div className="flex items-center gap-2 flex-wrap">
                          <ActivityTypeBadge type={act.activity_type} />
                          <span className="font-semibold text-sm text-slate-800 dark:text-slate-200">{act.title}</span>
                          <ActivityStatusBadge status={act.status} />
                        </div>
                        <p className="text-xs text-slate-600 dark:text-slate-400 leading-relaxed">{act.description}</p>
                        <div className="flex items-center gap-3 text-[11px] text-slate-400 dark:text-slate-500">
                          <span>⏱ ~{act.estimated_duration_minutes} min</span>
                          {act.question_id && (
                            <Link href={`/practice?skill_id=${act.skill_id}`} className="text-indigo-600 dark:text-indigo-400 hover:underline font-semibold">
                              Practice Question #{act.question_id} →
                            </Link>
                          )}
                        </div>
                      </div>
                      <div className="flex items-center gap-2 self-center">
                        {act.status === "NOT_STARTED" && (
                          <button onClick={() => handleActivityStatusChange(act.id, "IN_PROGRESS")} className="px-3 py-1.5 rounded-lg text-xs font-semibold bg-indigo-50 dark:bg-indigo-900/20 text-indigo-700 dark:text-indigo-400 hover:bg-indigo-100 dark:hover:bg-indigo-900/30 transition-colors">Start</button>
                        )}
                        {act.status === "IN_PROGRESS" && (
                          <button onClick={() => handleActivityStatusChange(act.id, "COMPLETED")} className="px-3 py-1.5 rounded-lg text-xs font-semibold bg-emerald-600 text-white hover:bg-emerald-700 transition-colors shadow-sm">Mark Done</button>
                        )}
                        {act.status !== "COMPLETED" && act.status !== "SKIPPED" && (
                          <button onClick={() => handleActivityStatusChange(act.id, "SKIPPED")} className="px-2.5 py-1.5 rounded-lg text-xs text-slate-400 dark:text-slate-500 hover:text-slate-600 dark:hover:text-slate-300 transition-colors">Skip</button>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            ))}

            {/* Disclaimer */}
            <div className="rounded-2xl border border-slate-200 dark:border-white/5 bg-slate-50 dark:bg-white/5 p-5 text-xs text-slate-600 dark:text-slate-400 space-y-2">
              <h4 className="font-bold text-slate-800 dark:text-slate-200 uppercase tracking-wide text-xs">Remediation Methodology</h4>
              <p className="leading-relaxed">{currentPlan.methodology_disclaimer}</p>
            </div>
          </div>
        )}

        {!loading && !currentPlan && (
          <div className="bg-white dark:bg-[#13141a] rounded-2xl border border-slate-200 dark:border-white/5 p-12 text-center shadow-sm space-y-3">
            <span className="text-4xl">📚</span>
            <h3 className="text-lg font-bold text-slate-900 dark:text-white">No Remediation Plan Selected</h3>
            <p className="text-xs text-slate-500 dark:text-slate-400 max-w-md mx-auto">Select a target skill and click "Generate Remediation Plan" to create your personalized learning path.</p>
          </div>
        )}
      </div>
    </AppShell>
  );
}

export default function RemediationPage() {
  return (
    <Suspense fallback={
      <AppShell>
        <div className="flex items-center justify-center min-h-[60vh]">
          <p className="text-slate-500 dark:text-slate-400 animate-pulse">Loading Remediation Engine…</p>
        </div>
      </AppShell>
    }>
      <RemediationContent />
    </Suspense>
  );
}
