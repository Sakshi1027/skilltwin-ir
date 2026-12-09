"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { createUser, createProfile, getRoles, assignRole, Role } from "../../services/api";
import { setDevUserId } from "../../services/devSession";
import { useTheme } from "../../components/theme/ThemeProvider";
import { ArrowRightIcon, MoonIcon, SparklesIcon, SunIcon } from "../../components/ui/Icons";

interface FormData {
  name: string;
  email: string;
  password: string;
  college: string;
  education: string;
  graduation_year: string;
  experience_level: string;
}

interface FormErrors {
  name?: string;
  email?: string;
  password?: string;
  college?: string;
  education?: string;
  graduation_year?: string;
  experience_level?: string;
}

type Step = "details" | "role";

function validateForm(data: FormData): FormErrors {
  const errors: FormErrors = {};

  if (!data.name.trim()) {
    errors.name = "Full name is required.";
  }

  if (!data.email.trim()) {
    errors.email = "Email is required.";
  } else if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(data.email)) {
    errors.email = "Please enter a valid email address.";
  }

  if (!data.password || data.password.length < 8) {
    errors.password = "Password must be at least 8 characters.";
  }

  if (!data.college.trim()) {
    errors.college = "College / university is required.";
  }

  if (!data.education.trim()) {
    errors.education = "Education / degree is required.";
  }

  if (!data.graduation_year.trim()) {
    errors.graduation_year = "Graduation year is required.";
  } else {
    const year = parseInt(data.graduation_year, 10);
    if (isNaN(year) || year < 1900 || year > 2100) {
      errors.graduation_year = "Please enter a valid graduation year (e.g. 2027).";
    }
  }

  if (!data.experience_level) {
    errors.experience_level = "Experience level is required.";
  }

  return errors;
}

function InputField({
  id,
  label,
  type = "text",
  name,
  value,
  placeholder,
  error,
  disabled,
  onChange,
}: {
  id: string;
  label: string;
  type?: string;
  name: string;
  value: string;
  placeholder?: string;
  error?: string;
  disabled: boolean;
  onChange: (e: React.ChangeEvent<HTMLInputElement>) => void;
}) {
  return (
    <div className="space-y-1.5">
      <label
        htmlFor={id}
        className="block text-xs font-semibold uppercase tracking-wider text-slate-600 dark:text-slate-300"
      >
        {label}
      </label>
      <input
        id={id}
        type={type}
        name={name}
        value={value}
        onChange={onChange}
        placeholder={placeholder}
        disabled={disabled}
        className={`w-full rounded-xl border px-3.5 py-2.5 text-sm bg-slate-50 dark:bg-[#161b28] text-slate-900 dark:text-slate-100 placeholder:text-slate-400 focus:outline-none focus:ring-2 transition-all ${
          error
            ? "border-rose-400 focus:ring-rose-500/30"
            : "border-slate-200 dark:border-slate-700 focus:ring-indigo-500/30 focus:border-indigo-500"
        } disabled:opacity-50 disabled:cursor-not-allowed`}
        aria-describedby={error ? `${id}-error` : undefined}
        aria-invalid={error ? "true" : "false"}
      />
      {error && (
        <p id={`${id}-error`} className="text-xs font-medium text-rose-600 dark:text-rose-400 flex items-center gap-1">
          <span aria-hidden="true">⚠</span> {error}
        </p>
      )}
    </div>
  );
}

export default function OnboardingPage() {
  const router = useRouter();
  const { theme, toggleTheme } = useTheme();

  const [step, setStep] = useState<Step>("details");
  const [formData, setFormData] = useState<FormData>({
    name: "",
    email: "",
    password: "",
    college: "",
    education: "",
    graduation_year: "",
    experience_level: "",
  });
  const [errors, setErrors] = useState<FormErrors>({});
  const [submitting, setSubmitting] = useState(false);
  const [apiError, setApiError] = useState<string | null>(null);

  const [roles, setRoles] = useState<Role[]>([]);
  const [loadingRoles, setLoadingRoles] = useState(false);
  const [rolesError, setRolesError] = useState<string | null>(null);
  const [selectedRoleId, setSelectedRoleId] = useState<number | null>(null);
  const [assigningRole, setAssigningRole] = useState(false);
  const [assignRoleError, setAssignRoleError] = useState<string | null>(null);

  const [createdUserId, setCreatedUserId] = useState<number | null>(null);

  const handleDetailsSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setApiError(null);

    const validationErrors = validateForm(formData);
    if (Object.keys(validationErrors).length > 0) {
      setErrors(validationErrors);
      return;
    }
    setErrors({});

    setSubmitting(true);
    try {
      const user = await createUser({
        name: formData.name,
        email: formData.email,
        password: formData.password,
      });

      await createProfile({
        user_id: user.id,
        education: formData.education,
        college: formData.college,
        graduation_year: parseInt(formData.graduation_year, 10),
        experience_level: formData.experience_level,
      });

      setCreatedUserId(user.id);

      setLoadingRoles(true);
      setRolesError(null);
      const roleList = await getRoles();
      setRoles(roleList);
      setLoadingRoles(false);

      setStep("role");
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : "An unexpected error occurred.";
      setApiError(message);
      setLoadingRoles(false);
    } finally {
      setSubmitting(false);
    }
  };

  const handleRoleSubmit = async () => {
    if (selectedRoleId === null || createdUserId === null) return;

    setAssignRoleError(null);
    setAssigningRole(true);
    try {
      await assignRole(createdUserId, selectedRoleId);
      setDevUserId(createdUserId);
      router.push("/dashboard");
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : "Failed to assign role. Please try again.";
      setAssignRoleError(message);
    } finally {
      setAssigningRole(false);
    }
  };

  const handleChange = (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => {
    const { name, value } = e.target;
    setFormData((prev) => ({ ...prev, [name]: value }));
    if (errors[name as keyof FormErrors]) {
      setErrors((prev) => ({ ...prev, [name]: undefined }));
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
          {theme === "dark" ? <SunIcon className="w-4 h-4 text-amber-400" /> : <MoonIcon className="w-4 h-4" />}
        </button>
      </div>

      {/* Step 1: Details */}
      {step === "details" && (
        <div className="w-full max-w-lg mx-auto my-8 animate-fade-in">
          <div className="mb-6 text-center">
            <span className="inline-block mb-3 px-3 py-1 rounded-full text-xs font-semibold tracking-wide text-indigo-600 dark:text-indigo-300 bg-indigo-50 dark:bg-indigo-950/60 border border-indigo-200 dark:border-indigo-800">
              Step 1 of 2
            </span>
            <h1 className="text-2xl sm:text-3xl font-bold tracking-tight text-slate-900 dark:text-white">
              Create your account
            </h1>
            <p className="mt-1.5 text-sm text-slate-500 dark:text-slate-400">
              Enter your academic details to personalize your SkillTwin roadmap.
            </p>
          </div>

          <form
            onSubmit={handleDetailsSubmit}
            noValidate
            className="rounded-2xl border border-slate-200/80 dark:border-slate-800 bg-white dark:bg-[#111520] p-6 sm:p-8 shadow-sm space-y-4"
          >
            <InputField
              id="name"
              label="Full Name"
              name="name"
              value={formData.name}
              placeholder="e.g. Sakshi Sharma"
              error={errors.name}
              disabled={submitting}
              onChange={handleChange}
            />
            <InputField
              id="email"
              label="Email Address"
              type="email"
              name="email"
              value={formData.email}
              placeholder="e.g. sakshi@example.com"
              error={errors.email}
              disabled={submitting}
              onChange={handleChange}
            />
            <InputField
              id="password"
              label="Password"
              type="password"
              name="password"
              value={formData.password}
              placeholder="Minimum 8 characters"
              error={errors.password}
              disabled={submitting}
              onChange={handleChange}
            />
            <InputField
              id="college"
              label="College / University"
              name="college"
              value={formData.college}
              placeholder="e.g. RV College of Engineering"
              error={errors.college}
              disabled={submitting}
              onChange={handleChange}
            />
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <InputField
                id="education"
                label="Education / Degree"
                name="education"
                value={formData.education}
                placeholder="e.g. BE Computer Science"
                error={errors.education}
                disabled={submitting}
                onChange={handleChange}
              />
              <InputField
                id="graduation_year"
                label="Graduation Year"
                type="number"
                name="graduation_year"
                value={formData.graduation_year}
                placeholder="e.g. 2027"
                error={errors.graduation_year}
                disabled={submitting}
                onChange={handleChange}
              />
            </div>

            <div className="space-y-1.5">
              <label
                htmlFor="experience_level"
                className="block text-xs font-semibold uppercase tracking-wider text-slate-600 dark:text-slate-300"
              >
                Experience Level
              </label>
              <select
                id="experience_level"
                name="experience_level"
                value={formData.experience_level}
                onChange={handleChange}
                disabled={submitting}
                className={`w-full rounded-xl border px-3.5 py-2.5 text-sm bg-slate-50 dark:bg-[#161b28] text-slate-900 dark:text-slate-100 focus:outline-none focus:ring-2 transition-all ${
                  errors.experience_level
                    ? "border-rose-400 focus:ring-rose-500/30"
                    : "border-slate-200 dark:border-slate-700 focus:ring-indigo-500/30 focus:border-indigo-500"
                } disabled:opacity-50`}
                aria-describedby={errors.experience_level ? "experience_level-error" : undefined}
                aria-invalid={errors.experience_level ? "true" : "false"}
              >
                <option value="">Select experience level…</option>
                <option value="Beginner">Beginner</option>
                <option value="Intermediate">Intermediate</option>
                <option value="Advanced">Advanced</option>
              </select>
              {errors.experience_level && (
                <p id="experience_level-error" className="text-xs font-medium text-rose-600 dark:text-rose-400 flex items-center gap-1">
                  <span aria-hidden="true">⚠</span> {errors.experience_level}
                </p>
              )}
            </div>

            {apiError && (
              <div
                role="alert"
                className="rounded-xl border border-rose-200 dark:border-rose-800/70 bg-rose-50 dark:bg-rose-950/40 px-4 py-3 text-xs font-medium text-rose-700 dark:text-rose-300"
              >
                <strong>Error:</strong> {apiError}
              </div>
            )}

            <button
              id="submit-details-btn"
              type="submit"
              disabled={submitting}
              className="w-full rounded-xl bg-indigo-600 hover:bg-indigo-500 active:bg-indigo-700 text-white font-semibold py-3 px-4 text-sm shadow-sm shadow-indigo-500/20 flex items-center justify-center gap-2 transition-all duration-150 focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 disabled:opacity-60 disabled:cursor-not-allowed"
            >
              <span>{submitting ? "Creating your profile…" : "Continue"}</span>
              {!submitting && <ArrowRightIcon className="w-4 h-4" />}
            </button>
          </form>

          <p className="mt-6 text-center text-sm text-slate-500 dark:text-slate-400">
            Already have an account?{" "}
            <Link href="/login" className="font-semibold text-indigo-600 dark:text-indigo-400 hover:underline">
              Log in
            </Link>
          </p>
          <p className="mt-2.5 text-center">
            <Link href="/" className="text-xs font-medium text-slate-400 hover:text-slate-600 dark:hover:text-slate-300 transition-colors">
              ← Back to home
            </Link>
          </p>
        </div>
      )}

      {/* Step 2: Role Selection */}
      {step === "role" && (
        <div className="w-full max-w-2xl mx-auto my-8 animate-fade-in">
          <div className="mb-8 text-center">
            <span className="inline-block mb-3 px-3 py-1 rounded-full text-xs font-semibold tracking-wide text-indigo-600 dark:text-indigo-300 bg-indigo-50 dark:bg-indigo-950/60 border border-indigo-200 dark:border-indigo-800">
              Step 2 of 2
            </span>
            <h1 className="text-2xl sm:text-3xl font-bold tracking-tight text-slate-900 dark:text-white">
              Choose your target role
            </h1>
            <p className="mt-1.5 text-sm text-slate-500 dark:text-slate-400">
              Select the role you are preparing to interview for.
            </p>
          </div>

          {loadingRoles && (
            <p className="text-center text-sm text-slate-500 dark:text-slate-400 py-8">Loading roles…</p>
          )}
          {rolesError && (
            <div role="alert" className="rounded-xl border border-rose-200 dark:border-rose-800 bg-rose-50 dark:bg-rose-950/40 px-4 py-3 text-sm text-rose-700 dark:text-rose-300 text-center">
              {rolesError}
            </div>
          )}

          {!loadingRoles && !rolesError && (
            <>
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 mb-8">
                {roles.map((role) => {
                  const isSelected = selectedRoleId === role.id;
                  return (
                    <button
                      key={role.id}
                      id={`role-card-${role.id}`}
                      type="button"
                      onClick={() => setSelectedRoleId(role.id)}
                      className={`relative text-left rounded-2xl border-2 p-5 transition-all duration-150 focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 ${
                        isSelected
                          ? "border-indigo-500 bg-indigo-50/70 dark:bg-indigo-950/40 shadow-md"
                          : "border-slate-200 dark:border-slate-800 bg-white dark:bg-[#111520] hover:border-indigo-300 dark:hover:border-indigo-700 hover:shadow-sm"
                      }`}
                      aria-pressed={isSelected}
                    >
                      {isSelected && (
                        <span className="absolute top-3 right-3 text-indigo-600 dark:text-indigo-400 text-base font-bold">✓</span>
                      )}
                      <p className="font-bold text-slate-900 dark:text-white text-sm">{role.name}</p>
                      <p className="mt-1.5 text-xs text-slate-500 dark:text-slate-400 leading-relaxed">
                        {role.description ?? `Prepare for ${role.name} interviews.`}
                      </p>
                    </button>
                  );
                })}
              </div>

              {assignRoleError && (
                <div role="alert" className="mb-4 rounded-xl border border-rose-200 dark:border-rose-800 bg-rose-50 dark:bg-rose-950/40 px-4 py-3 text-sm text-rose-700 dark:text-rose-300">
                  <strong>Error:</strong> {assignRoleError}
                </div>
              )}

              <div className="flex justify-center">
                <button
                  id="confirm-role-btn"
                  type="button"
                  disabled={selectedRoleId === null || assigningRole}
                  onClick={handleRoleSubmit}
                  className="px-10 py-3.5 rounded-xl bg-indigo-600 hover:bg-indigo-500 active:bg-indigo-700 text-white font-semibold text-sm shadow-sm shadow-indigo-500/20 inline-flex items-center gap-2 transition-all duration-150 focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 disabled:opacity-50 disabled:cursor-not-allowed"
                >
                  <span>
                    {assigningRole
                      ? "Saving…"
                      : selectedRoleId === null
                      ? "Select a role to continue"
                      : "Continue to Dashboard"}
                  </span>
                  {selectedRoleId !== null && !assigningRole && <ArrowRightIcon className="w-4 h-4" />}
                </button>
              </div>
            </>
          )}
        </div>
      )}

      {/* Subtle footer */}
      <p className="text-center text-xs text-slate-400 dark:text-slate-500">
        SkillTwin — Adaptive Technical Interview Readiness
      </p>
    </main>
  );
}
