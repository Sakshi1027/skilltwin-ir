"use client";

/**
 * src/app/page.tsx — SkillTwin-IR Dashboard (Phase 5)
 *
 * Shows:
 *   • Login / user identity panel
 *   • Skills Detected from Resume (separate from practice performance)
 *   • Practice Skills entry point
 *   • Recent practice sessions summary
 */

import { useEffect, useState } from "react";
import Link from "next/link";
import {
  getDevUserId,
  setDevUserId,
  clearDevUserId,
} from "../../services/devSession";
import {
  loginByEmail,
  createUser,
  getUser,
  getUserSkills,
  getUserAssessments,
  type User,
  type UserSkill,
  type AssessmentSession,
} from "../../services/api";

// ---------------------------------------------------------------------------
// Difficulty badge colour
// ---------------------------------------------------------------------------
const diffBadge: Record<string, string> = {
  easy: "bg-emerald-500/20 text-emerald-300 border border-emerald-500/30",
  medium: "bg-amber-500/20 text-amber-300 border border-amber-500/30",
  hard: "bg-rose-500/20 text-rose-300 border border-rose-500/30",
};

// Category icon (emoji)
const categoryIcon: Record<string, string> = {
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
  default: "📚",
};

// Group skills by category
function groupByCategory(skills: UserSkill[]): Record<string, UserSkill[]> {
  return skills.reduce(
    (acc, s) => {
      const cat = "category" in s ? (s as any).category || "Other" : "Other";
      if (!acc[cat]) acc[cat] = [];
      acc[cat].push(s);
      return acc;
    },
    {} as Record<string, UserSkill[]>
  );
}

// ---------------------------------------------------------------------------
// Main component
// ---------------------------------------------------------------------------
export default function DashboardPage() {
  const [userId, setUserId] = useState<number | null>(null);
  const [user, setUser] = useState<User | null>(null);
  const [skills, setSkills] = useState<UserSkill[]>([]);
  const [sessions, setSessions] = useState<AssessmentSession[]>([]);
  const [loginEmail, setLoginEmail] = useState("");
  const [registerName, setRegisterName] = useState("");
  const [registerEmail, setRegisterEmail] = useState("");
  const [authMode, setAuthMode] = useState<"login" | "register">("login");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // On mount — restore session from localStorage
  useEffect(() => {
    const stored = getDevUserId();
    if (stored) {
      setUserId(stored);
    }
  }, []);

  // Fetch user data whenever userId changes
  useEffect(() => {
    if (!userId) return;
    const load = async () => {
      try {
        const [u, s, a] = await Promise.all([
          getUser(userId),
          getUserSkills(userId).catch(() => []),
          getUserAssessments(userId).catch(() => []),
        ]);
        setUser(u);
        setSkills(s);
        setSessions(a);
      } catch {
        // user no longer exists in DB — clear session
        clearDevUserId();
        setUserId(null);
      }
    };
    load();
  }, [userId]);

  // ---------------------------------------------------------------------------
  // Auth handlers
  // ---------------------------------------------------------------------------
  async function handleLogin(e: React.FormEvent) {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const u = await loginByEmail(loginEmail.trim());
      setDevUserId(u.id);
      setUserId(u.id);
    } catch (err: any) {
      setError(err.message || "Login failed");
    } finally {
      setLoading(false);
    }
  }

  async function handleRegister(e: React.FormEvent) {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const u = await createUser({
        name: registerName.trim(),
        email: registerEmail.trim(),
      });
      setDevUserId(u.id);
      setUserId(u.id);
    } catch (err: any) {
      setError(err.message || "Registration failed");
    } finally {
      setLoading(false);
    }
  }

  function handleSignOut() {
    clearDevUserId();
    setUserId(null);
    setUser(null);
    setSkills([]);
    setSessions([]);
  }

  // ---------------------------------------------------------------------------
  // Compute practice stats
  // ---------------------------------------------------------------------------
  const completedSessions = sessions.filter((s) => s.status === "completed");

  // ---------------------------------------------------------------------------
  // Auth gate
  // ---------------------------------------------------------------------------
  if (!userId || !user) {
    return (
      <div className="min-h-screen bg-[#0a0a0f] flex items-center justify-center p-4">
        <div className="w-full max-w-md">
          {/* Header */}
          <div className="text-center mb-8">
            <div className="inline-flex items-center gap-2 mb-4">
              <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-violet-500 to-indigo-600 flex items-center justify-center text-white font-bold text-lg">
                S
              </div>
              <span className="text-2xl font-bold text-white">SkillTwin-IR</span>
            </div>
            <p className="text-zinc-400 text-sm">
              AI-powered interview readiness platform
            </p>
          </div>

          {/* Card */}
          <div className="bg-[#12121a] border border-white/10 rounded-2xl p-8 shadow-2xl">
            {/* Tab switcher */}
            <div className="flex rounded-xl bg-white/5 p-1 mb-6">
              {(["login", "register"] as const).map((mode) => (
                <button
                  key={mode}
                  onClick={() => { setAuthMode(mode); setError(null); }}
                  className={`flex-1 py-2 rounded-lg text-sm font-medium transition-all ${
                    authMode === mode
                      ? "bg-violet-600 text-white shadow"
                      : "text-zinc-400 hover:text-white"
                  }`}
                >
                  {mode === "login" ? "Sign In" : "Register"}
                </button>
              ))}
            </div>

            {error && (
              <div className="mb-4 px-4 py-3 rounded-xl bg-rose-500/10 border border-rose-500/20 text-rose-400 text-sm">
                {error}
              </div>
            )}

            {authMode === "login" ? (
              <form onSubmit={handleLogin} className="space-y-4">
                <div>
                  <label className="block text-xs font-medium text-zinc-400 mb-1.5">
                    Email
                  </label>
                  <input
                    type="email"
                    value={loginEmail}
                    onChange={(e) => setLoginEmail(e.target.value)}
                    placeholder="you@example.com"
                    required
                    className="w-full px-4 py-3 rounded-xl bg-white/5 border border-white/10 text-white placeholder-zinc-600 focus:outline-none focus:border-violet-500 transition-colors text-sm"
                  />
                </div>
                <button
                  type="submit"
                  disabled={loading}
                  className="w-full py-3 rounded-xl bg-violet-600 hover:bg-violet-500 text-white font-medium transition-colors disabled:opacity-50 text-sm"
                >
                  {loading ? "Signing in…" : "Sign In"}
                </button>
              </form>
            ) : (
              <form onSubmit={handleRegister} className="space-y-4">
                <div>
                  <label className="block text-xs font-medium text-zinc-400 mb-1.5">
                    Full Name
                  </label>
                  <input
                    type="text"
                    value={registerName}
                    onChange={(e) => setRegisterName(e.target.value)}
                    placeholder="Priya Sharma"
                    required
                    className="w-full px-4 py-3 rounded-xl bg-white/5 border border-white/10 text-white placeholder-zinc-600 focus:outline-none focus:border-violet-500 transition-colors text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-zinc-400 mb-1.5">
                    Email
                  </label>
                  <input
                    type="email"
                    value={registerEmail}
                    onChange={(e) => setRegisterEmail(e.target.value)}
                    placeholder="you@example.com"
                    required
                    className="w-full px-4 py-3 rounded-xl bg-white/5 border border-white/10 text-white placeholder-zinc-600 focus:outline-none focus:border-violet-500 transition-colors text-sm"
                  />
                </div>
                <button
                  type="submit"
                  disabled={loading}
                  className="w-full py-3 rounded-xl bg-violet-600 hover:bg-violet-500 text-white font-medium transition-colors disabled:opacity-50 text-sm"
                >
                  {loading ? "Creating account…" : "Create Account"}
                </button>
              </form>
            )}
          </div>
        </div>
      </div>
    );
  }

  // ---------------------------------------------------------------------------
  // Dashboard (authenticated)
  // ---------------------------------------------------------------------------
  const grouped = groupByCategory(skills);

  return (
    <div className="min-h-screen bg-[#0a0a0f] text-white">
      {/* Nav */}
      <nav className="border-b border-white/5 bg-[#0a0a0f]/80 backdrop-blur-xl sticky top-0 z-10">
        <div className="max-w-6xl mx-auto px-6 h-14 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <div className="w-7 h-7 rounded-lg bg-gradient-to-br from-violet-500 to-indigo-600 flex items-center justify-center text-white font-bold text-sm">
              S
            </div>
            <span className="font-bold text-white">SkillTwin-IR</span>
          </div>
          <div className="flex items-center gap-4">
            <span className="text-sm text-zinc-400">
              {user.name}
            </span>
            <button
              onClick={handleSignOut}
              className="text-xs text-zinc-500 hover:text-zinc-300 transition-colors"
            >
              Sign out
            </button>
          </div>
        </div>
      </nav>

      <main className="max-w-6xl mx-auto px-6 py-10 space-y-10">
        {/* Hero greeting */}
        <div>
          <h1 className="text-3xl font-bold text-white">
            Welcome back, {user.name.split(" ")[0]}! 👋
          </h1>
          <p className="text-zinc-400 mt-1 text-sm">
            Track your interview preparation and practice skills below.
          </p>
        </div>

        {/* Stats row */}
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          {[
            { label: "Skills Detected", value: skills.length, icon: "🎯", color: "violet" },
            { label: "Practice Sessions", value: completedSessions.length, icon: "📝", color: "emerald" },
            { label: "In Progress", value: sessions.filter(s => s.status === "in_progress").length, icon: "⏳", color: "amber" },
            { label: "Account ID", value: `#${user.id}`, icon: "🔑", color: "indigo" },
          ].map((stat) => (
            <div
              key={stat.label}
              className="bg-[#12121a] border border-white/5 rounded-2xl p-5"
            >
              <div className="text-2xl mb-1">{stat.icon}</div>
              <div className="text-2xl font-bold text-white">{stat.value}</div>
              <div className="text-xs text-zinc-500 mt-0.5">{stat.label}</div>
            </div>
          ))}
        </div>

        {/* Main grid */}
        <div className="grid md:grid-cols-2 gap-6">
          {/* ── Skills Detected from Resume ── */}
          <div className="bg-[#12121a] border border-white/5 rounded-2xl p-6">
            <div className="flex items-center justify-between mb-5">
              <div>
                <h2 className="font-semibold text-white text-base">
                  Skills Detected from Resume
                </h2>
                <p className="text-xs text-zinc-500 mt-0.5">
                  Skills found by parsing your uploaded resume. These are{" "}
                  <span className="text-zinc-400 font-medium">not</span> mastery scores.
                </p>
              </div>
              <Link
                href="/resume"
                className="text-xs text-violet-400 hover:text-violet-300 transition-colors"
              >
                Upload →
              </Link>
            </div>

            {skills.length === 0 ? (
              <div className="text-center py-8">
                <p className="text-zinc-500 text-sm">No resume uploaded yet.</p>
                <Link
                  href="/resume"
                  className="inline-block mt-3 px-4 py-2 rounded-xl bg-violet-600/20 text-violet-400 text-xs hover:bg-violet-600/30 transition-colors border border-violet-500/20"
                >
                  Upload Resume
                </Link>
              </div>
            ) : (
              <div className="space-y-4">
                {Object.entries(grouped).map(([cat, catSkills]) => (
                  <div key={cat}>
                    <div className="flex items-center gap-1.5 mb-2">
                      <span>{categoryIcon[cat] ?? categoryIcon.default}</span>
                      <span className="text-xs font-medium text-zinc-400">{cat}</span>
                    </div>
                    <div className="flex flex-wrap gap-2">
                      {catSkills.map((s) => (
                        <span
                          key={s.skill_id}
                          className="px-2.5 py-1 rounded-lg bg-white/5 border border-white/10 text-xs text-zinc-300"
                        >
                          {s.skill_name}
                        </span>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* ── Practice Skills ── */}
          <div className="bg-gradient-to-br from-violet-900/30 to-indigo-900/30 border border-violet-500/20 rounded-2xl p-6 flex flex-col">
            <div className="flex-1">
              <div className="w-12 h-12 rounded-xl bg-violet-600/30 flex items-center justify-center text-2xl mb-4">
                🏋️
              </div>
              <h2 className="font-semibold text-white text-lg mb-2">
                Practice Skills
              </h2>
              <p className="text-sm text-zinc-400 leading-relaxed mb-4">
                Select a skill and difficulty level. Answer MCQ questions, get
                immediate feedback, and collect your{" "}
                <strong className="text-white">performance data</strong>.
              </p>
              <ul className="space-y-2 mb-6">
                {["Select a skill from the full question bank", "Choose difficulty: Easy / Medium / Hard", "Answer one question at a time", "Get instant feedback and explanations", "See your accuracy at the end"].map((item) => (
                  <li key={item} className="flex items-start gap-2 text-xs text-zinc-400">
                    <span className="text-violet-400 mt-0.5">✓</span>
                    {item}
                  </li>
                ))}
              </ul>
            </div>
            <Link
              href="/practice"
              className="block text-center py-3 rounded-xl bg-violet-600 hover:bg-violet-500 text-white font-medium transition-all hover:shadow-lg hover:shadow-violet-500/20 text-sm"
            >
              Start Practicing →
            </Link>
          </div>
        </div>

        {/* Recent practice sessions */}
        {completedSessions.length > 0 && (
          <div className="bg-[#12121a] border border-white/5 rounded-2xl p-6">
            <h2 className="font-semibold text-white mb-4">
              Recent Practice Sessions
            </h2>
            <div className="space-y-3">
              {completedSessions.slice(0, 5).map((s) => (
                <div
                  key={s.id}
                  className="flex items-center justify-between py-3 px-4 rounded-xl bg-white/3 border border-white/5"
                >
                  <div>
                    <span className="text-sm text-white capitalize">
                      {s.assessment_type}
                    </span>
                    <span className="text-xs text-zinc-500 ml-2">
                      {new Date(s.started_at).toLocaleDateString()}
                    </span>
                  </div>
                  <span className="text-xs px-2 py-1 rounded-lg bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
                    Completed
                  </span>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Important note */}
        <div className="bg-amber-500/5 border border-amber-500/15 rounded-2xl p-5">
          <p className="text-xs text-amber-400/80 leading-relaxed">
            <strong className="text-amber-400">Note:</strong>{" "}
            &quot;Skills Detected&quot; and &quot;Practice Performance&quot; are separate concepts.
            Resume detection tells us what appeared in your resume. Practice performance tells us how
            you actually answered questions. These will be combined by the Skill Twin in a future
            phase — not here.
          </p>
        </div>
      </main>
    </div>
  );
}
