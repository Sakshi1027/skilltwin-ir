"use client";

import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import {
  getUser,
  getProfile,
  getUserRoles,
  getRole,
  getUserResumes,
  getUserSkills,
  getSkillTwin,
  getRoleReadiness,
  getTimedPracticeHistory,
  listMockInterviews,
  getUserAssessments,
  uploadResume,
  deleteResume,
  User,
  StudentProfile,
  Role,
  Resume,
  UserSkill,
  SkillTwinEntry,
  ReadinessAssessmentResponse,
  TimedPracticeHistoryItem,
  MockInterviewHistoryItem,
  AssessmentSession,
} from "../../services/api";
import { getDevUserId } from "../../services/devSession";
import { AppShell } from "../../components/layout/AppShell";
import { StatCard } from "../../components/ui/StatCard";
import { ProgressRing } from "../../components/ui/ProgressRing";
import { SkillChip, ProficiencyLevel } from "../../components/ui/SkillChip";
import { ActionCard } from "../../components/ui/ActionCard";
import { DashboardSkeleton } from "../../components/ui/Skeleton";
import {
  WeeklyActivityHeatmap,
} from "../../components/dashboard/WeeklyActivityHeatmap";
import {
  SkillRadarChart,
  RadarAxis,
} from "../../components/dashboard/SkillRadarChart";
import {
  ArrowRightIcon,
  BrainCircuitIcon,
  Code2Icon,
  FileTextIcon,
  FlameIcon,
  MicIcon,
  PlusIcon,
  RefreshCwIcon,
  SparklesIcon,
  TargetIcon,
  TimerIcon,
  TrashIcon,
  UploadCloudIcon,
  WrenchIcon,
} from "../../components/ui/Icons";

interface DashboardData {
  user: User;
  profile: StudentProfile;
  activeRole: Role | null;
  resumes: Resume[];
  skills: UserSkill[];
  twinEntries: SkillTwinEntry[];
  readiness: ReadinessAssessmentResponse | null;
  timedHistory: TimedPracticeHistoryItem[];
  interviews: MockInterviewHistoryItem[];
  assessments: AssessmentSession[];
}

type SkillCategory =
  | "All"
  | "Languages"
  | "DSA"
  | "Web/Backend"
  | "ML/AI"
  | "DevOps/Tools";

const CATEGORIES: SkillCategory[] = [
  "All",
  "Languages",
  "DSA",
  "Web/Backend",
  "ML/AI",
  "DevOps/Tools",
];

function classifySkillCategory(name: string, rawCategory?: string | null): Exclude<SkillCategory, "All"> {
  const n = `${name} ${rawCategory ?? ""}`.toLowerCase();
  if (
    /python|java\b|c\+\+|c\b|javascript|typescript|go\b|rust|sql/.test(n)
  ) {
    return "Languages";
  }
  if (
    /array|hash|linked list|stack|queue|tree|graph|dynamic programming|dsa|algorithm|sorting|recursion/.test(
      n
    )
  ) {
    return "DSA";
  }
  if (
    /machine learning|deep learning|neural|nlp|natural language|computer vision|pytorch|tensorflow|scikit|data preprocessing|model evaluation|statistics|probability|data analysis/.test(
      n
    )
  ) {
    return "ML/AI";
  }
  if (
    /docker|kubernetes|aws|azure|gcp|git|github|linux|ci\/cd|devops/.test(n)
  ) {
    return "DevOps/Tools";
  }
  return "Web/Backend";
}

function getInitials(name: string): string {
  const parts = name.trim().split(/\s+/);
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
}

function computeStreakDays(dates: string[]): number {
  if (dates.length === 0) return 0;
  const uniqueDays = new Set(dates.map((d) => d.slice(0, 10)));
  const cursor = new Date();
  let streak = 0;
  // Allow streak to start today or yesterday
  const todayKey = cursor.toISOString().slice(0, 10);
  if (!uniqueDays.has(todayKey)) {
    cursor.setDate(cursor.getDate() - 1);
  }
  while (uniqueDays.has(cursor.toISOString().slice(0, 10))) {
    streak += 1;
    cursor.setDate(cursor.getDate() - 1);
  }
  return streak;
}

export default function DashboardPage() {
  const router = useRouter();

  const [data, setData] = useState<DashboardData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Skills filter
  const [selectedCategory, setSelectedCategory] = useState<SkillCategory>("All");

  // Resume upload state
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [dragActive, setDragActive] = useState(false);
  const [deletingId, setDeletingId] = useState<number | null>(null);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const loadData = useCallback(async (userId: number) => {
    try {
      const [user, profile, roles, resumes, skills] = await Promise.all([
        getUser(userId),
        getProfile(userId),
        getUserRoles(userId),
        getUserResumes(userId),
        getUserSkills(userId),
      ]);

      const activeStudentRole = roles.find((r) => r.is_active) ?? null;
      const [activeRole, twinRes, timedRes, interviewRes, assessmentRes] =
        await Promise.all([
          activeStudentRole
            ? getRole(activeStudentRole.role_id).catch(() => null)
            : Promise.resolve(null),
          getSkillTwin(userId).catch(() => null),
          getTimedPracticeHistory(userId).catch(() => []),
          listMockInterviews(userId).catch(() => []),
          getUserAssessments(userId).catch(() => []),
        ]);

      const readiness = activeRole
        ? await getRoleReadiness(userId, activeRole.id).catch(() => null)
        : null;

      setData({
        user,
        profile,
        activeRole,
        resumes,
        skills,
        twinEntries: twinRes?.skill_twin ?? [],
        readiness,
        timedHistory: timedRes,
        interviews: interviewRes,
        assessments: assessmentRes,
      });
    } catch (err: unknown) {
      const message =
        err instanceof Error ? err.message : "Failed to load dashboard data.";
      setError(message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    const userId = getDevUserId();
    if (!userId) {
      router.replace("/onboarding");
      return;
    }
    loadData(userId);
  }, [router, loadData]);

  // Resume handlers
  const handlePickedFile = (file: File) => {
    setSelectedFile(file);
    setUploadError(null);
  };

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files.length > 0) {
      handlePickedFile(e.target.files[0]);
    }
  };

  const handleDrop = (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setDragActive(false);
    if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
      handlePickedFile(e.dataTransfer.files[0]);
    }
  };

  const handleUploadResume = async () => {
    if (!selectedFile || !data) return;

    if (selectedFile.size > 5 * 1024 * 1024) {
      setUploadError("File is too large. Maximum size is 5 MB.");
      return;
    }

    setUploading(true);
    setUploadError(null);

    try {
      await uploadResume(data.user.id, selectedFile);
      await loadData(data.user.id);
      setSelectedFile(null);
      if (fileInputRef.current) {
        fileInputRef.current.value = "";
      }
    } catch (err: unknown) {
      const message =
        err instanceof Error ? err.message : "Failed to upload resume.";
      setUploadError(message);
    } finally {
      setUploading(false);
    }
  };

  const handleDeleteResume = async (resumeId: number) => {
    if (!data) return;
    if (
      !confirm(
        "Delete this resume? Skills associated with it will be updated."
      )
    ) {
      return;
    }

    setDeletingId(resumeId);
    setDeleteError(null);
    try {
      await deleteResume(resumeId);
      await loadData(data.user.id);
    } catch (err: unknown) {
      const message =
        err instanceof Error ? err.message : "Failed to delete resume.";
      setDeleteError(message);
    } finally {
      setDeletingId(null);
    }
  };

  // Derived analytics
  const twinBySkillId = useMemo(() => {
    const map = new Map<number, SkillTwinEntry>();
    if (!data) return map;
    for (const entry of data.twinEntries) {
      map.set(entry.skill_id, entry);
    }
    return map;
  }, [data]);

  const enrichedSkills = useMemo(() => {
    if (!data) return [];
    const seen = new Set<number>();
    const list: {
      skillId: number;
      name: string;
      category: Exclude<SkillCategory, "All">;
      proficiency: ProficiencyLevel;
      progress: number;
      fromResume: boolean;
    }[] = [];

    for (const s of data.skills) {
      seen.add(s.skill_id);
      const twin = twinBySkillId.get(s.skill_id);
      const pct = twin ? Math.round(twin.knowledge_estimate * 100) : 45;
      const prof: ProficiencyLevel =
        pct >= 70 ? "Strong" : pct >= 45 ? "Intermediate" : "Beginner";
      list.push({
        skillId: s.skill_id,
        name: s.skill_name,
        category: classifySkillCategory(s.skill_name),
        proficiency: prof,
        progress: pct,
        fromResume: s.source === "resume",
      });
    }

    for (const t of data.twinEntries) {
      if (seen.has(t.skill_id)) continue;
      const pct = Math.round(t.knowledge_estimate * 100);
      const prof: ProficiencyLevel =
        pct >= 70 ? "Strong" : pct >= 45 ? "Intermediate" : "Beginner";
      list.push({
        skillId: t.skill_id,
        name: t.skill_name,
        category: classifySkillCategory(t.skill_name, t.skill_category),
        proficiency: prof,
        progress: pct,
        fromResume: false,
      });
    }

    return list.sort((a, b) => b.progress - a.progress || a.name.localeCompare(b.name));
  }, [data, twinBySkillId]);

  const filteredSkills = useMemo(() => {
    if (selectedCategory === "All") return enrichedSkills;
    return enrichedSkills.filter((s) => s.category === selectedCategory);
  }, [enrichedSkills, selectedCategory]);

  const activityDates = useMemo(() => {
    if (!data) return [];
    return [
      ...data.timedHistory.map((t) => t.started_at),
      ...data.interviews.map((i) => i.started_at),
      ...data.assessments.map((a) => a.started_at),
    ].filter(Boolean);
  }, [data]);

  const streakDays = useMemo(
    () => computeStreakDays(activityDates),
    [activityDates]
  );

  // Loading state
  if (loading) {
    return (
      <AppShell>
        <DashboardSkeleton />
      </AppShell>
    );
  }

  // Error state
  if (error) {
    return (
      <AppShell>
        <div className="max-w-md mx-auto mt-16 rounded-2xl border border-rose-200 dark:border-rose-900/60 bg-white dark:bg-[#111520] p-8 text-center shadow-sm space-y-4">
          <div className="w-12 h-12 rounded-2xl bg-rose-50 dark:bg-rose-950/60 text-rose-600 dark:text-rose-400 flex items-center justify-center mx-auto text-xl font-bold">
            !
          </div>
          <h2 className="text-lg font-bold text-slate-900 dark:text-white">
            Unable to load dashboard
          </h2>
          <p className="text-sm text-slate-500 dark:text-slate-400">{error}</p>
          <button
            type="button"
            onClick={() => window.location.reload()}
            className="inline-flex items-center justify-center px-5 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white text-sm font-semibold transition-colors"
          >
            Try again
          </button>
        </div>
      </AppShell>
    );
  }

  if (!data) return null;

  const { user, profile, activeRole, resumes, twinEntries, readiness, interviews } = data;
  const firstName = user.name.split(/\s+/)[0] || user.name;
  const completedInterviews = interviews.filter(
    (i) => i.status === "COMPLETED"
  ).length;
  const skillsMastered = enrichedSkills.filter((s) => s.progress >= 70).length;

  const readinessPct =
    readiness?.assessed_skill_readiness ??
    readiness?.readiness_estimate ??
    (twinEntries.length > 0
      ? Math.round(
          (twinEntries.reduce((acc, s) => acc + s.knowledge_estimate, 0) /
            twinEntries.length) *
            100
        )
      : 0);

  // Weakest skills for recommendations & radar gaps
  const weakTwin = [...twinEntries]
    .sort((a, b) => a.knowledge_estimate - b.knowledge_estimate)
    .slice(0, 3);

  const recommendedActions = [
    weakTwin[0]
      ? {
          title: `Revisit ${weakTwin[0].skill_name} (${Math.round(
            weakTwin[0].knowledge_estimate * 100
          )}% mastery)`,
          description:
            "Targeted Bayesian gap detected. Inspect prerequisite roots or run focused drills.",
          href: "/root-cause",
          icon: <WrenchIcon className="w-5 h-5" />,
          estimatedTime: "15 min",
          ctaLabel: "Diagnose",
          accent: "rose" as const,
          badge: "Priority",
        }
      : {
          title: "Take your Diagnostic Assessment",
          description:
            "Establish an initial Bayesian Skill Twin baseline across core interview topics.",
          href: "/diagnostic",
          icon: <SparklesIcon className="w-5 h-5" />,
          estimatedTime: "12 min",
          ctaLabel: "Start",
          accent: "indigo" as const,
          badge: "Baseline",
        },
    {
      title: "Take a 20-min Timed DSA Test",
      description:
        "Sharpen speed and accuracy under real interview time pressure.",
      href: "/timed-practice",
      icon: <TimerIcon className="w-5 h-5" />,
      estimatedTime: "20 min",
      ctaLabel: "Start",
      accent: "amber" as const,
    },
    {
      title:
        completedInterviews === 0
          ? "Complete your first Mock Interview"
          : "Practice Coding in Docker Sandbox",
      description:
        completedInterviews === 0
          ? "Simulate a structured technical interview with instant rubric feedback."
          : "Solve algorithmic problems with real test-case execution and Skill Twin updates.",
      href: completedInterviews === 0 ? "/mock-interview" : "/coding",
      icon:
        completedInterviews === 0 ? (
          <MicIcon className="w-5 h-5" />
        ) : (
          <Code2Icon className="w-5 h-5" />
        ),
      estimatedTime: "25 min",
      ctaLabel: "Launch",
      accent: "emerald" as const,
    },
  ];

  // Radar axes by category
  const radarAxes: RadarAxis[] = (
    ["Languages", "DSA", "Web/Backend", "ML/AI", "DevOps/Tools"] as const
  ).map((cat) => {
    const items = enrichedSkills.filter((s) => s.category === cat);
    const avg =
      items.length > 0
        ? Math.round(items.reduce((acc, s) => acc + s.progress, 0) / items.length)
        : 20;
    return { label: cat, studentPct: avg, targetPct: 75 };
  });

  const skillGaps = (readiness?.skill_breakdown ?? [])
    .filter((b) => (b.knowledge_estimate ?? 0) < 0.7)
    .slice(0, 4)
    .map((b) => ({
      name: b.skill_name,
      currentPct: Math.round((b.knowledge_estimate ?? 0) * 100),
      targetPct: 75,
    }));

  const fallbackGaps =
    skillGaps.length > 0
      ? skillGaps
      : weakTwin.map((w) => ({
          name: w.skill_name,
          currentPct: Math.round(w.knowledge_estimate * 100),
          targetPct: 75,
        }));

  // ATS-style indicator derived from resume presence + detected skill coverage
  const atsScore =
    resumes.length === 0
      ? 0
      : Math.min(96, 52 + Math.min(data.skills.length, 10) * 4);

  const notifications = [
    ...(weakTwin[0]
      ? [
          {
            id: "weak-skill",
            title: `${weakTwin[0].skill_name} needs attention`,
            detail: `Current estimate ${Math.round(
              weakTwin[0].knowledge_estimate * 100
            )}%. Run Root Cause Analysis.`,
            href: "/root-cause",
          },
        ]
      : []),
    ...(resumes.length === 0
      ? [
          {
            id: "no-resume",
            title: "Upload your resume",
            detail: "Extract your baseline skills in seconds.",
            href: "/profile",
          },
        ]
      : []),
  ];

  return (
    <AppShell
      userName={user.name}
      userRole={activeRole?.name ?? "No role selected"}
      streakDays={streakDays}
      notifications={notifications}
    >
      <div className="space-y-8 animate-fade-in">
        {/* 1. Hero Greeting */}
        <section className="rounded-2xl border border-indigo-200/70 dark:border-indigo-900/60 bg-gradient-to-br from-indigo-600 via-indigo-600 to-violet-600 p-6 sm:p-8 text-white shadow-md shadow-indigo-500/15 flex flex-col md:flex-row md:items-center md:justify-between gap-6">
          <div className="space-y-2 max-w-2xl">
            <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-white/15 text-xs font-semibold backdrop-blur-xs">
              <SparklesIcon className="w-3.5 h-3.5" />
              <span>
                {activeRole
                  ? `Target Track: ${activeRole.name}`
                  : "Set your target role to personalize readiness"}
              </span>
            </div>
            <h1
              id="dashboard-heading"
              className="text-2xl sm:text-3xl font-bold tracking-tight"
            >
              Welcome back, {firstName} 👋
            </h1>
            <p className="text-sm sm:text-base text-indigo-100">
              {weakTwin[0]
                ? `Focus on ${weakTwin[0].skill_name} today — small targeted sessions raise your readiness fastest.`
                : "Stay consistent with short daily drills to sharpen your interview edge."}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-3 shrink-0">
            <Link
              href="/timed-practice"
              className="inline-flex items-center gap-2 px-5 py-3 rounded-xl bg-white text-indigo-700 hover:bg-indigo-50 font-semibold text-sm shadow-sm transition-all"
            >
              <span>Continue Practicing</span>
              <ArrowRightIcon className="w-4 h-4" />
            </Link>
            <Link
              href="/mock-interview"
              className="inline-flex items-center gap-2 px-4 py-3 rounded-xl bg-white/15 hover:bg-white/25 text-white font-semibold text-sm border border-white/20 transition-all"
            >
              <MicIcon className="w-4 h-4" />
              <span>Mock Interview</span>
            </Link>
          </div>
        </section>

        {/* 2. Stats Row (4 cards) */}
        <section
          aria-label="Key progress metrics"
          className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4"
        >
          <StatCard
            title="Interview Readiness"
            value={`${Math.round(readinessPct)}%`}
            trend={readiness?.readiness_status?.replace(/_/g, " ") ?? "Baseline"}
            trendTone={
              readinessPct >= 70
                ? "emerald"
                : readinessPct >= 45
                ? "amber"
                : "indigo"
            }
            subtitle={activeRole?.name ?? "Select a target role"}
            icon={<TargetIcon className="w-4 h-4" />}
            rightSlot={
              <ProgressRing
                value={readinessPct}
                size={58}
                strokeWidth={5}
                colorClass={
                  readinessPct >= 70
                    ? "text-emerald-500"
                    : readinessPct >= 45
                    ? "text-amber-500"
                    : "text-indigo-500"
                }
              />
            }
          />
          <StatCard
            title="Skills Mastered"
            value={skillsMastered}
            trend={`of ${enrichedSkills.length} tracked`}
            trendTone="emerald"
            subtitle="Skills ≥ 70% Bayesian mastery"
            icon={<BrainCircuitIcon className="w-4 h-4" />}
          />
          <StatCard
            title="Practice Streak"
            value={`${streakDays} day${streakDays === 1 ? "" : "s"}`}
            trend={streakDays > 0 ? "Active" : "Start today"}
            trendTone={streakDays > 0 ? "amber" : "neutral"}
            subtitle={`${activityDates.length} total sessions logged`}
            icon={<FlameIcon className="w-4 h-4" />}
          />
          <StatCard
            title="Mock Interviews"
            value={completedInterviews}
            trend={
              readiness?.mock_interview_signal?.average_score_percentage != null
                ? `${Math.round(
                    readiness.mock_interview_signal.average_score_percentage
                  )}% avg`
                : "Ready"
            }
            trendTone="indigo"
            subtitle="Completed AI interview sessions"
            icon={<MicIcon className="w-4 h-4" />}
          />
        </section>

        {/* Main 2-column grid + Right sidebar */}
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-8 items-start">
          {/* Left / Main 2 Columns */}
          <div className="lg:col-span-2 space-y-8">
            {/* 3. Recommended Next Steps */}
            <section aria-labelledby="recommended-heading">
              <div className="flex items-center justify-between mb-4">
                <div>
                  <h2
                    id="recommended-heading"
                    className="text-lg font-bold text-slate-900 dark:text-white"
                  >
                    Recommended Next Steps
                  </h2>
                  <p className="text-xs text-slate-500 dark:text-slate-400">
                    Personalized actions prioritized by your Skill Twin evidence
                  </p>
                </div>
                <Link
                  href="/remediation"
                  className="text-xs font-semibold text-indigo-600 dark:text-indigo-400 hover:underline"
                >
                  View study plan →
                </Link>
              </div>
              <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                {recommendedActions.map((act) => (
                  <ActionCard key={act.title} {...act} />
                ))}
              </div>
            </section>

            {/* 4. Skills Grid with Category Filter Tabs */}
            <section className="rounded-2xl border border-slate-200/80 dark:border-slate-800 bg-white dark:bg-[#111520] p-6 shadow-sm">
              <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 pb-5 border-b border-slate-100 dark:border-slate-800">
                <div>
                  <h2 className="text-lg font-bold text-slate-900 dark:text-white">
                    Your Skill Inventory
                  </h2>
                  <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
                    Color-coded mastery across resume &amp; assessment signals
                  </p>
                </div>
                <Link
                  href="/practice"
                  className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-indigo-50 hover:bg-indigo-100 dark:bg-indigo-950/60 dark:hover:bg-indigo-900/60 text-indigo-700 dark:text-indigo-300 text-xs font-semibold transition-colors self-start sm:self-auto"
                >
                  <PlusIcon className="w-3.5 h-3.5" />
                  <span>Add / Practice Skill</span>
                </Link>
              </div>

              {/* Category Tabs */}
              <div
                className="flex items-center gap-2 overflow-x-auto py-4"
                role="tablist"
                aria-label="Filter skills by category"
              >
                {CATEGORIES.map((cat) => {
                  const active = selectedCategory === cat;
                  return (
                    <button
                      key={cat}
                      type="button"
                      role="tab"
                      aria-selected={active}
                      onClick={() => setSelectedCategory(cat)}
                      className={`px-3 py-1.5 rounded-full text-xs font-semibold whitespace-nowrap transition-colors ${
                        active
                          ? "bg-indigo-600 text-white shadow-xs"
                          : "bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300 hover:bg-slate-200 dark:hover:bg-slate-700"
                      }`}
                    >
                      {cat}
                    </button>
                  );
                })}
              </div>

              {filteredSkills.length === 0 ? (
                <div className="rounded-xl border border-dashed border-slate-200 dark:border-slate-800 p-8 text-center">
                  <p className="text-sm font-medium text-slate-700 dark:text-slate-300">
                    No skills in {selectedCategory} yet.
                  </p>
                  <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">
                    Upload a resume or complete a diagnostic assessment to populate this category.
                  </p>
                </div>
              ) : (
                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
                  {filteredSkills.map((sk) => (
                    <SkillChip
                      key={sk.skillId}
                      name={sk.name}
                      category={sk.category}
                      proficiency={sk.proficiency}
                      progress={sk.progress}
                      fromResume={sk.fromResume}
                      onClick={() => router.push("/skill-twin")}
                    />
                  ))}
                </div>
              )}
            </section>

            {/* 5. Weekly Activity Heatmap */}
            <WeeklyActivityHeatmap activityDates={activityDates} />

            {/* 6. Radar Chart + Skill Gaps */}
            <SkillRadarChart
              axes={radarAxes}
              gaps={fallbackGaps}
              roleName={activeRole?.name ?? "Software Engineer"}
            />

            {/* 7. Quick-Launch Practice Cards */}
            <section aria-labelledby="quick-launch-heading">
              <h2
                id="quick-launch-heading"
                className="text-lg font-bold text-slate-900 dark:text-white mb-4"
              >
                Quick Launch
              </h2>
              <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
                <ActionCard
                  title="Diagnostic Assessment"
                  description="Calibrate your baseline Skill Twin across core topics."
                  href="/diagnostic"
                  icon={<SparklesIcon className="w-5 h-5" />}
                  ctaLabel="Start Test"
                  accent="rose"
                />
                <ActionCard
                  title="Coding Practice"
                  description="Write, run & submit real solutions in isolated Docker sandboxes."
                  href="/coding"
                  icon={<Code2Icon className="w-5 h-5" />}
                  ctaLabel="Open IDE"
                  accent="emerald"
                />
                <ActionCard
                  title="Timed Practice"
                  description="Timed topic drills with pace & accuracy analytics."
                  href="/timed-practice"
                  icon={<TimerIcon className="w-5 h-5" />}
                  ctaLabel="Start Timer"
                  accent="amber"
                />
                <ActionCard
                  title="Mock Interview"
                  description="Full technical Q&A simulation with rubric evaluation."
                  href="/mock-interview"
                  icon={<MicIcon className="w-5 h-5" />}
                  ctaLabel="Enter Room"
                  accent="indigo"
                />
              </div>
            </section>
          </div>

          {/* Right Sidebar */}
          <aside className="space-y-6">
            {/* Compact Profile Card (no raw email as main content) */}
            <section className="rounded-2xl border border-slate-200/80 dark:border-slate-800 bg-white dark:bg-[#111520] p-6 shadow-sm">
              <div className="flex items-start justify-between gap-3">
                <div className="flex items-center gap-3.5 min-w-0">
                  <div className="w-12 h-12 rounded-2xl bg-gradient-to-br from-indigo-500 to-violet-600 text-white font-bold text-base flex items-center justify-center shrink-0 shadow-sm">
                    {getInitials(user.name)}
                  </div>
                  <div className="min-w-0">
                    <h2 className="text-base font-bold text-slate-900 dark:text-white truncate">
                      {user.name}
                    </h2>
                    <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-semibold bg-indigo-50 text-indigo-700 dark:bg-indigo-950/60 dark:text-indigo-300 mt-1">
                      {activeRole?.name ?? "Target role unset"}
                    </span>
                  </div>
                </div>
                <Link
                  href="/profile"
                  className="px-3 py-1.5 rounded-xl border border-slate-200 dark:border-slate-700 text-xs font-semibold text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-800 transition-colors"
                >
                  Edit
                </Link>
              </div>

              <dl className="mt-5 pt-4 border-t border-slate-100 dark:border-slate-800 grid grid-cols-2 gap-y-3 gap-x-4 text-xs">
                <div>
                  <dt className="text-slate-400 dark:text-slate-500">College</dt>
                  <dd className="font-semibold text-slate-800 dark:text-slate-200 mt-0.5 truncate">
                    {profile.college ?? "—"}
                  </dd>
                </div>
                <div>
                  <dt className="text-slate-400 dark:text-slate-500">
                    Graduation
                  </dt>
                  <dd className="font-semibold text-slate-800 dark:text-slate-200 mt-0.5">
                    {profile.graduation_year ?? "—"}
                  </dd>
                </div>
                <div>
                  <dt className="text-slate-400 dark:text-slate-500">
                    Experience
                  </dt>
                  <dd className="font-semibold text-slate-800 dark:text-slate-200 mt-0.5">
                    {profile.experience_level ?? "—"}
                  </dd>
                </div>
                <div>
                  <dt className="text-slate-400 dark:text-slate-500">
                    Education
                  </dt>
                  <dd className="font-semibold text-slate-800 dark:text-slate-200 mt-0.5 truncate">
                    {profile.education ?? "—"}
                  </dd>
                </div>
              </dl>
            </section>

            {/* Resume Card with Drag & Drop + ATS Score Indicator */}
            <section className="rounded-2xl border border-slate-200/80 dark:border-slate-800 bg-white dark:bg-[#111520] p-6 shadow-sm space-y-4">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <FileTextIcon className="w-4 h-4 text-indigo-500" />
                  <h2 className="text-base font-bold text-slate-900 dark:text-white">
                    Resume &amp; ATS Signal
                  </h2>
                </div>
                {resumes.length > 0 && (
                  <span className="px-2.5 py-0.5 rounded-full text-xs font-bold bg-emerald-50 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300 border border-emerald-200 dark:border-emerald-800/60">
                    ATS {atsScore}%
                  </span>
                )}
              </div>

              {deleteError && (
                <div className="rounded-xl bg-rose-50 dark:bg-rose-950/50 border border-rose-200 dark:border-rose-800 p-2.5 text-xs text-rose-700 dark:text-rose-300">
                  {deleteError}
                </div>
              )}

              {resumes.length > 0 ? (
                <div className="space-y-2.5">
                  {resumes.map((r) => (
                    <div
                      key={r.id}
                      className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-[#161b28] p-3 flex items-center justify-between gap-3"
                    >
                      <div className="min-w-0">
                        <p
                          className="text-xs font-semibold text-slate-900 dark:text-white truncate"
                          title={r.file_name}
                        >
                          {r.file_name}
                        </p>
                        <p className="text-[11px] text-slate-500 dark:text-slate-400 mt-0.5">
                          Uploaded{" "}
                          {new Date(r.uploaded_at).toLocaleDateString()}
                        </p>
                      </div>
                      <button
                        type="button"
                        onClick={() => handleDeleteResume(r.id)}
                        disabled={deletingId === r.id}
                        aria-label={`Delete ${r.file_name}`}
                        className="p-1.5 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50 dark:hover:bg-rose-950/50 disabled:opacity-50 transition-colors"
                      >
                        <TrashIcon className="w-4 h-4" />
                      </button>
                    </div>
                  ))}
                </div>
              ) : (
                <p className="text-xs text-slate-500 dark:text-slate-400">
                  Upload your resume (PDF/DOCX) to auto-detect technical skills.
                </p>
              )}

              {/* Drag and Drop Zone */}
              <div
                onDragOver={(e) => {
                  e.preventDefault();
                  setDragActive(true);
                }}
                onDragLeave={() => setDragActive(false)}
                onDrop={handleDrop}
                onClick={() => fileInputRef.current?.click()}
                role="button"
                tabIndex={0}
                onKeyDown={(e) => {
                  if (e.key === "Enter" || e.key === " ") {
                    e.preventDefault();
                    fileInputRef.current?.click();
                  }
                }}
                aria-label="Drop resume file here or click to browse"
                className={`rounded-xl border-2 border-dashed p-4 text-center cursor-pointer transition-colors ${
                  dragActive
                    ? "border-indigo-500 bg-indigo-50/70 dark:bg-indigo-950/40"
                    : "border-slate-200 dark:border-slate-700 hover:border-indigo-400 dark:hover:border-indigo-600 bg-slate-50/50 dark:bg-[#141926]"
                }`}
              >
                <input
                  type="file"
                  accept=".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                  onChange={handleFileChange}
                  ref={fileInputRef}
                  disabled={uploading}
                  className="hidden"
                />
                <UploadCloudIcon className="w-6 h-6 text-indigo-500 mx-auto mb-1.5" />
                <p className="text-xs font-semibold text-slate-700 dark:text-slate-200">
                  {selectedFile
                    ? selectedFile.name
                    : "Drop PDF/DOCX or click to browse"}
                </p>
                <p className="text-[11px] text-slate-400 mt-0.5">
                  Max size 5 MB
                </p>
              </div>

              {uploadError && (
                <div className="rounded-xl bg-rose-50 dark:bg-rose-950/50 border border-rose-200 dark:border-rose-800 p-2.5 text-xs text-rose-700 dark:text-rose-300">
                  {uploadError}
                </div>
              )}

              {uploading && (
                <div className="space-y-1.5">
                  <div className="h-1.5 w-full rounded-full bg-slate-200 dark:bg-slate-800 overflow-hidden">
                    <div className="h-full w-2/3 rounded-full bg-indigo-500 animate-pulse" />
                  </div>
                  <p className="text-[11px] text-center text-slate-500 dark:text-slate-400">
                    Analyzing resume &amp; extracting skills…
                  </p>
                </div>
              )}

              <button
                type="button"
                onClick={handleUploadResume}
                disabled={!selectedFile || uploading}
                className="w-full py-2.5 px-4 rounded-xl bg-indigo-600 hover:bg-indigo-500 disabled:bg-slate-200 dark:disabled:bg-slate-800 disabled:text-slate-400 text-white text-xs font-semibold flex items-center justify-center gap-2 transition-colors"
              >
                <RefreshCwIcon className="w-3.5 h-3.5" />
                <span>
                  {uploading
                    ? "Analyzing..."
                    : resumes.length > 0
                    ? "Re-analyze Resume"
                    : "Upload & Analyze"}
                </span>
              </button>
            </section>

            {/* Dynamic Skill Twin Mini Preview Card */}
            <section className="rounded-2xl border border-slate-200/80 dark:border-slate-800 bg-white dark:bg-[#111520] p-6 shadow-sm space-y-4">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <BrainCircuitIcon className="w-4 h-4 text-indigo-500" />
                  <h2 className="text-base font-bold text-slate-900 dark:text-white">
                    Skill Twin Preview
                  </h2>
                </div>
                <Link
                  href="/skill-twin"
                  className="text-xs font-semibold text-indigo-600 dark:text-indigo-400 hover:underline"
                >
                  Open →
                </Link>
              </div>

              {twinEntries.length === 0 ? (
                <p className="text-xs text-slate-500 dark:text-slate-400">
                  Complete a diagnostic or practice session to initialize your Bayesian Skill Twin model.
                </p>
              ) : (
                <div className="space-y-3">
                  {twinEntries.slice(0, 4).map((entry) => {
                    const pct = Math.round(entry.knowledge_estimate * 100);
                    const barColor =
                      pct >= 70
                        ? "bg-emerald-500"
                        : pct >= 45
                        ? "bg-amber-500"
                        : "bg-rose-500";
                    return (
                      <div key={entry.skill_id}>
                        <div className="flex justify-between text-xs mb-1">
                          <span className="font-medium text-slate-800 dark:text-slate-200 truncate">
                            {entry.skill_name}
                          </span>
                          <span className="font-semibold text-slate-600 dark:text-slate-400 tabular-nums">
                            {pct}%
                          </span>
                        </div>
                        <div className="h-1.5 w-full rounded-full bg-slate-100 dark:bg-slate-800 overflow-hidden">
                          <div
                            className={`h-full rounded-full ${barColor}`}
                            style={{ width: `${Math.max(5, pct)}%` }}
                          />
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}

              <Link
                href="/skill-graph"
                className="block w-full text-center py-2 px-3 rounded-xl bg-slate-100 dark:bg-slate-800 hover:bg-slate-200 dark:hover:bg-slate-700 text-xs font-semibold text-slate-700 dark:text-slate-200 transition-colors"
              >
                Explore Skill Dependency Graph
              </Link>
            </section>
          </aside>
        </div>
      </div>
    </AppShell>
  );
}
