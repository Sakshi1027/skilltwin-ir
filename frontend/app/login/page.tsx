"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { loginByEmail } from "../../services/api";
import { setDevUserId } from "../../services/devSession";
import { useTheme } from "../../components/theme/ThemeProvider";
import {
  ArrowRightIcon,
  BrainCircuitIcon,
  Code2Icon,
  MicIcon,
  MoonIcon,
  SparklesIcon,
  SunIcon,
} from "../../components/ui/Icons";

export default function LoginPage() {
  const router = useRouter();
  const { theme, toggleTheme } = useTheme();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [emailError, setEmailError] = useState<string | null>(null);
  const [passwordError, setPasswordError] = useState<string | null>(null);
  const [apiError, setApiError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const validate = (value: string) => {
    if (!value.trim()) return "Email is required.";
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value))
      return "Please enter a valid email address.";
    return null;
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setApiError(null);

    const err = validate(email);
    if (err) {
      setEmailError(err);
      return;
    }
    setEmailError(null);
    if (!password) {
      setPasswordError("Password is required.");
      return;
    }
    setPasswordError(null);
    setLoading(true);

    try {
      const user = await loginByEmail(email.trim().toLowerCase(), password);
      setDevUserId(user.id);
      router.push("/dashboard");
    } catch (err: unknown) {
      const message =
        err instanceof Error ? err.message : "An unexpected error occurred.";
      setApiError(message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <main className="min-h-screen bg-slate-50 dark:bg-[#090b10] text-slate-900 dark:text-slate-100 flex flex-col justify-between px-4 py-8 sm:py-12 transition-colors duration-200">
      {/* Top Bar */}
      <div className="w-full max-w-5xl mx-auto flex items-center justify-between">
        <Link
          href="/"
          className="inline-flex items-center gap-2.5 focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 rounded-xl"
        >
          <div className="w-8 h-8 rounded-xl bg-gradient-to-br from-indigo-500 to-violet-600 flex items-center justify-center text-white shadow-sm shadow-indigo-500/30">
            <SparklesIcon className="w-4 h-4" />
          </div>
          <span className="font-bold text-base tracking-tight text-slate-900 dark:text-white">
            SkillTwin
          </span>
          <span className="text-[10px] font-semibold px-1.5 py-0.5 rounded-md bg-indigo-50 text-indigo-600 dark:bg-indigo-950/70 dark:text-indigo-300">
            AI
          </span>
        </Link>

        <button
          type="button"
          onClick={toggleTheme}
          className="p-2 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#111520] text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
          aria-label={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
          title={theme === "dark" ? "Light mode" : "Dark mode"}
        >
          {theme === "dark" ? (
            <SunIcon className="w-4 h-4 text-amber-400" />
          ) : (
            <MoonIcon className="w-4 h-4" />
          )}
        </button>
      </div>

      {/* Center Auth Card */}
      <div className="w-full max-w-md mx-auto my-8 animate-fade-in">
        <div className="text-center mb-6">
          <h1 className="text-2xl sm:text-3xl font-bold tracking-tight text-slate-900 dark:text-white">
            Welcome back
          </h1>
          <p className="mt-2 text-sm text-slate-500 dark:text-slate-400">
            Sign in with your email to pick up your interview prep right where you left off.
          </p>
        </div>

        <form
          onSubmit={handleSubmit}
          noValidate
          className="rounded-2xl border border-slate-200/80 dark:border-slate-800 bg-white dark:bg-[#111520] p-6 sm:p-8 shadow-sm space-y-5"
        >
          {/* Email field */}
          <div className="space-y-1.5">
            <label
              htmlFor="login-email"
              className="block text-xs font-semibold uppercase tracking-wider text-slate-600 dark:text-slate-300"
            >
              Email Address
            </label>
            <input
              id="login-email"
              type="email"
              name="email"
              value={email}
              onChange={(e) => {
                setEmail(e.target.value);
                if (emailError) setEmailError(null);
                if (apiError) setApiError(null);
              }}
              placeholder="e.g. sakshi@example.com"
              disabled={loading}
              className={`w-full rounded-xl border px-3.5 py-2.5 text-sm bg-slate-50 dark:bg-[#161b28] text-slate-900 dark:text-slate-100 placeholder:text-slate-400 focus:outline-none focus:ring-2 transition-all ${
                emailError
                  ? "border-rose-400 focus:ring-rose-500/30"
                  : "border-slate-200 dark:border-slate-700 focus:ring-indigo-500/30 focus:border-indigo-500"
              } disabled:opacity-50 disabled:cursor-not-allowed`}
              aria-describedby={emailError ? "login-email-error" : undefined}
              aria-invalid={emailError ? "true" : "false"}
            />
            {emailError && (
              <p
                id="login-email-error"
                className="text-xs font-medium text-rose-600 dark:text-rose-400"
              >
                {emailError}
              </p>
            )}
          </div>

          {/* Password field */}
          <div className="space-y-1.5">
            <label
              htmlFor="login-password"
              className="block text-xs font-semibold uppercase tracking-wider text-slate-600 dark:text-slate-300"
            >
              Password
            </label>
            <input
              id="login-password"
              type="password"
              name="password"
              value={password}
              onChange={(e) => {
                setPassword(e.target.value);
                if (passwordError) setPasswordError(null);
                if (apiError) setApiError(null);
              }}
              placeholder="Enter your password"
              disabled={loading}
              className={`w-full rounded-xl border px-3.5 py-2.5 text-sm bg-slate-50 dark:bg-[#161b28] text-slate-900 dark:text-slate-100 placeholder:text-slate-400 focus:outline-none focus:ring-2 transition-all ${
                passwordError
                  ? "border-rose-400 focus:ring-rose-500/30"
                  : "border-slate-200 dark:border-slate-700 focus:ring-indigo-500/30 focus:border-indigo-500"
              } disabled:opacity-50 disabled:cursor-not-allowed`}
              aria-describedby={passwordError ? "login-password-error" : undefined}
              aria-invalid={passwordError ? "true" : "false"}
            />
            {passwordError && (
              <p
                id="login-password-error"
                className="text-xs font-medium text-rose-600 dark:text-rose-400"
              >
                {passwordError}
              </p>
            )}
          </div>

          {/* API error banner */}
          {apiError && (
            <div
              role="alert"
              className="rounded-xl border border-rose-200 dark:border-rose-800/70 bg-rose-50 dark:bg-rose-950/40 px-4 py-3 text-xs font-medium text-rose-700 dark:text-rose-300"
            >
              <strong>Sign in failed:</strong> {apiError}
            </div>
          )}

          <button
            id="login-submit-btn"
            type="submit"
            disabled={loading}
            className="w-full rounded-xl bg-indigo-600 hover:bg-indigo-500 active:bg-indigo-700 text-white font-semibold py-3 px-4 text-sm shadow-sm shadow-indigo-500/20 flex items-center justify-center gap-2 transition-all duration-150 focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 focus-visible:ring-offset-2 dark:focus-visible:ring-offset-[#111520] disabled:opacity-60 disabled:cursor-not-allowed"
          >
            <span>{loading ? "Signing in..." : "Sign In"}</span>
            {!loading && <ArrowRightIcon className="w-4 h-4" />}
          </button>

          <div className="pt-4 border-t border-slate-100 dark:border-slate-800 grid grid-cols-3 gap-2 text-center">
            <div className="rounded-xl bg-slate-50 dark:bg-[#161b28] p-2.5">
              <BrainCircuitIcon className="w-4 h-4 text-indigo-500 mx-auto" />
              <p className="text-[11px] font-medium text-slate-600 dark:text-slate-300 mt-1">
                Skill Twin
              </p>
            </div>
            <div className="rounded-xl bg-slate-50 dark:bg-[#161b28] p-2.5">
              <Code2Icon className="w-4 h-4 text-emerald-500 mx-auto" />
              <p className="text-[11px] font-medium text-slate-600 dark:text-slate-300 mt-1">
                Coding IDE
              </p>
            </div>
            <div className="rounded-xl bg-slate-50 dark:bg-[#161b28] p-2.5">
              <MicIcon className="w-4 h-4 text-amber-500 mx-auto" />
              <p className="text-[11px] font-medium text-slate-600 dark:text-slate-300 mt-1">
                Mock Rooms
              </p>
            </div>
          </div>
        </form>

        {/* Footer links */}
        <p className="mt-6 text-center text-sm text-slate-500 dark:text-slate-400">
          Don&apos;t have an account?{" "}
          <Link
            href="/onboarding"
            className="font-semibold text-indigo-600 dark:text-indigo-400 hover:underline"
          >
            Create one
          </Link>
        </p>

        <p className="mt-2.5 text-center">
          <Link
            href="/"
            className="text-xs font-medium text-slate-400 hover:text-slate-600 dark:hover:text-slate-300 transition-colors"
          >
            ← Back to home
          </Link>
        </p>
      </div>

      {/* Subtle footer */}
      <p className="text-center text-xs text-slate-400 dark:text-slate-500">
        SkillTwin — Adaptive Technical Interview Readiness
      </p>
    </main>
  );
}
