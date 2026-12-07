"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { getDevUserId } from "../../services/devSession";
import {
  getUser,
  getProfile,
  updateProfile,
  User,
  StudentProfile,
} from "../../services/api";
import { AppShell } from "../../components/layout/AppShell";

interface EditState {
  name: string;
  college: string;
  education: string;
  graduation_year: string;
  experience_level: string;
}

interface EditErrors {
  name?: string;
  college?: string;
  education?: string;
  graduation_year?: string;
  experience_level?: string;
}

function validateEdit(data: EditState): EditErrors {
  const errors: EditErrors = {};
  if (!data.college.trim()) errors.college = "College is required.";
  if (!data.education.trim()) errors.education = "Education is required.";
  if (!data.graduation_year.trim()) {
    errors.graduation_year = "Graduation year is required.";
  } else {
    const y = parseInt(data.graduation_year, 10);
    if (isNaN(y) || y < 1900 || y > 2100) errors.graduation_year = "Enter a valid year (e.g. 2027).";
  }
  if (!data.experience_level) errors.experience_level = "Experience level is required.";
  return errors;
}

export default function ProfilePage() {
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [profile, setProfile] = useState<StudentProfile | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [editing, setEditing] = useState(false);
  const [editState, setEditState] = useState<EditState>({ name: "", college: "", education: "", graduation_year: "", experience_level: "" });
  const [editErrors, setEditErrors] = useState<EditErrors>({});
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [saveSuccess, setSaveSuccess] = useState(false);

  useEffect(() => {
    const userId = getDevUserId();
    if (!userId) { router.replace("/onboarding"); return; }

    const load = async () => {
      try {
        const [u, p] = await Promise.all([getUser(userId), getProfile(userId)]);
        setUser(u);
        setProfile(p);
        setEditState({
          name: u.name,
          college: p.college ?? "",
          education: p.education ?? "",
          graduation_year: p.graduation_year ? String(p.graduation_year) : "",
          experience_level: p.experience_level ?? "",
        });
      } catch (err: unknown) {
        setLoadError(err instanceof Error ? err.message : "Failed to load profile.");
      } finally {
        setLoading(false);
      }
    };

    load();
  }, [router]);

  const handleEditChange = (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => {
    const { name, value } = e.target;
    setEditState((prev) => ({ ...prev, [name]: value }));
    if (editErrors[name as keyof EditErrors]) {
      setEditErrors((prev) => ({ ...prev, [name]: undefined }));
    }
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaveError(null);
    setSaveSuccess(false);
    const errors = validateEdit(editState);
    if (Object.keys(errors).length > 0) { setEditErrors(errors); return; }
    setEditErrors({});
    if (!user) return;
    setSaving(true);
    try {
      const updatedProfile = await updateProfile(user.id, {
        education: editState.education,
        college: editState.college,
        graduation_year: parseInt(editState.graduation_year, 10),
        experience_level: editState.experience_level,
      });
      setProfile(updatedProfile);
      setSaveSuccess(true);
      setEditing(false);
      setTimeout(() => setSaveSuccess(false), 3000);
    } catch (err: unknown) {
      setSaveError(err instanceof Error ? err.message : "Failed to save.");
    } finally {
      setSaving(false);
    }
  };

  const handleCancelEdit = () => {
    setEditing(false);
    setEditErrors({});
    setSaveError(null);
    if (user && profile) {
      setEditState({
        name: user.name,
        college: profile.college ?? "",
        education: profile.education ?? "",
        graduation_year: profile.graduation_year ? String(profile.graduation_year) : "",
        experience_level: profile.experience_level ?? "",
      });
    }
  };

  const initials = user?.name ? user.name.split(" ").map((n) => n[0]).join("").toUpperCase().slice(0, 2) : "?";

  if (loading) {
    return (
      <AppShell>
        <div className="flex items-center justify-center min-h-[60vh]">
          <div className="bg-white dark:bg-[#13141a] rounded-2xl border border-slate-200 dark:border-white/5 p-8 w-full max-w-md animate-pulse space-y-4">
            <div className="flex items-center gap-4">
              <div className="w-16 h-16 rounded-full bg-slate-200 dark:bg-white/10" />
              <div className="space-y-2 flex-1">
                <div className="h-5 bg-slate-200 dark:bg-white/10 rounded w-32" />
                <div className="h-3 bg-slate-100 dark:bg-white/5 rounded w-24" />
              </div>
            </div>
          </div>
        </div>
      </AppShell>
    );
  }

  if (loadError || !user || !profile) {
    return (
      <AppShell>
        <div className="flex items-center justify-center min-h-[60vh]">
          <div className="bg-white dark:bg-[#13141a] rounded-2xl border border-rose-200 dark:border-rose-900/50 p-8 max-w-md text-center shadow-sm space-y-4">
            <div className="w-12 h-12 rounded-full bg-rose-100 dark:bg-rose-900/30 flex items-center justify-center mx-auto text-rose-600 font-bold text-xl">!</div>
            <p className="text-slate-600 dark:text-slate-400 text-sm">{loadError ?? "Profile not found."}</p>
            <Link href="/dashboard" className="inline-block px-6 py-2.5 bg-indigo-600 hover:bg-indigo-700 text-white rounded-xl font-semibold text-sm transition-colors">
              Back to Dashboard
            </Link>
          </div>
        </div>
      </AppShell>
    );
  }

  const expLevelColor: Record<string, string> = {
    Beginner: "bg-emerald-50 dark:bg-emerald-900/20 text-emerald-700 dark:text-emerald-400 border-emerald-200 dark:border-emerald-900/40",
    Intermediate: "bg-amber-50 dark:bg-amber-900/20 text-amber-700 dark:text-amber-400 border-amber-200 dark:border-amber-900/40",
    Advanced: "bg-indigo-50 dark:bg-indigo-900/20 text-indigo-700 dark:text-indigo-400 border-indigo-200 dark:border-indigo-900/40",
  };

  return (
    <AppShell>
      <div className="max-w-4xl mx-auto space-y-6 animate-fade-in">
        {/* Profile header card */}
        <div className="bg-white dark:bg-[#13141a] rounded-2xl border border-slate-200 dark:border-white/5 shadow-sm p-6">
          <div className="flex items-center gap-5">
            {/* Avatar */}
            <div className="w-16 h-16 rounded-full bg-indigo-600 flex items-center justify-center text-white font-bold text-xl flex-shrink-0">
              {initials}
            </div>
            <div className="flex-1">
              <h1 className="text-xl font-bold text-slate-900 dark:text-white">{user.name}</h1>
              <p className="text-sm text-slate-500 dark:text-slate-400">{profile.college ?? "—"}</p>
              <div className="flex items-center gap-2 mt-2 flex-wrap">
                {profile.experience_level && (
                  <span className={`text-xs font-bold px-2.5 py-0.5 rounded-full border ${expLevelColor[profile.experience_level] ?? "bg-slate-100 dark:bg-white/10 text-slate-600 dark:text-slate-400 border-slate-200 dark:border-white/10"}`}>
                    {profile.experience_level}
                  </span>
                )}
                {profile.graduation_year && (
                  <span className="text-xs text-slate-500 dark:text-slate-400">Class of {profile.graduation_year}</span>
                )}
              </div>
            </div>
            {!editing && (
              <button
                onClick={() => setEditing(true)}
                className="px-4 py-2 rounded-xl border border-slate-200 dark:border-white/10 bg-white dark:bg-white/5 text-slate-700 dark:text-slate-300 text-sm font-semibold hover:bg-slate-50 dark:hover:bg-white/10 transition-colors"
              >
                Edit Profile
              </button>
            )}
          </div>
        </div>

        {saveSuccess && (
          <div className="bg-emerald-50 dark:bg-emerald-900/20 border border-emerald-200 dark:border-emerald-900/40 rounded-xl p-4 text-emerald-700 dark:text-emerald-400 text-sm font-medium">
            ✓ Profile updated successfully!
          </div>
        )}

        {/* Profile details card */}
        <div className="bg-white dark:bg-[#13141a] rounded-2xl border border-slate-200 dark:border-white/5 shadow-sm overflow-hidden">
          {editing ? (
            <form onSubmit={handleSave} className="p-6 space-y-5">
              <h2 className="font-bold text-slate-900 dark:text-white">Edit Profile</h2>

              {/* Name (read-only) */}
              <div className="space-y-1.5">
                <label className="block text-sm font-semibold text-slate-700 dark:text-slate-300">Full Name</label>
                <input
                  type="text"
                  value={editState.name}
                  disabled
                  className="w-full rounded-xl border border-slate-200 dark:border-white/10 px-3.5 py-2.5 text-sm text-slate-500 dark:text-slate-500 bg-slate-50 dark:bg-white/5 cursor-not-allowed"
                />
                <p className="text-xs text-slate-400 dark:text-slate-500">Name is set during onboarding and cannot be changed here.</p>
              </div>

              {[
                { id: "college", label: "College / University", placeholder: "e.g. RV College of Engineering" },
                { id: "education", label: "Education / Degree", placeholder: "e.g. BE Computer Science" },
                { id: "graduation_year", label: "Graduation Year", type: "number", placeholder: "e.g. 2027" },
              ].map((field) => (
                <div key={field.id} className="space-y-1.5">
                  <label htmlFor={field.id} className="block text-sm font-semibold text-slate-700 dark:text-slate-300">{field.label}</label>
                  <input
                    id={field.id}
                    name={field.id}
                    type={field.type ?? "text"}
                    value={editState[field.id as keyof EditState]}
                    onChange={handleEditChange}
                    placeholder={field.placeholder}
                    disabled={saving}
                    className={`w-full rounded-xl border px-3.5 py-2.5 text-sm bg-white dark:bg-[#1a1b22] text-slate-900 dark:text-slate-200 focus:outline-none focus:ring-2 transition-colors ${
                      editErrors[field.id as keyof EditErrors]
                        ? "border-rose-400 focus:ring-rose-300"
                        : "border-slate-200 dark:border-white/10 focus:ring-indigo-500"
                    } disabled:opacity-50`}
                  />
                  {editErrors[field.id as keyof EditErrors] && (
                    <p className="text-xs text-rose-600 dark:text-rose-400">{editErrors[field.id as keyof EditErrors]}</p>
                  )}
                </div>
              ))}

              <div className="space-y-1.5">
                <label htmlFor="experience_level" className="block text-sm font-semibold text-slate-700 dark:text-slate-300">Experience Level</label>
                <select
                  id="experience_level"
                  name="experience_level"
                  value={editState.experience_level}
                  onChange={handleEditChange}
                  disabled={saving}
                  className={`w-full rounded-xl border px-3.5 py-2.5 text-sm bg-white dark:bg-[#1a1b22] text-slate-900 dark:text-slate-200 focus:outline-none focus:ring-2 ${
                    editErrors.experience_level
                      ? "border-rose-400 focus:ring-rose-300"
                      : "border-slate-200 dark:border-white/10 focus:ring-indigo-500"
                  } disabled:opacity-50`}
                >
                  <option value="">Select…</option>
                  <option value="Beginner">Beginner</option>
                  <option value="Intermediate">Intermediate</option>
                  <option value="Advanced">Advanced</option>
                </select>
                {editErrors.experience_level && <p className="text-xs text-rose-600 dark:text-rose-400">{editErrors.experience_level}</p>}
              </div>

              {saveError && (
                <div className="rounded-xl border border-rose-200 dark:border-rose-900/40 bg-rose-50 dark:bg-rose-900/20 px-4 py-3 text-sm text-rose-700 dark:text-rose-400">
                  {saveError}
                </div>
              )}

              <div className="flex gap-3 pt-2">
                <button type="submit" disabled={saving} className="flex-1 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white font-bold py-2.5 text-sm transition-all disabled:opacity-60">
                  {saving ? "Saving…" : "Save Changes"}
                </button>
                <button type="button" onClick={handleCancelEdit} disabled={saving} className="flex-1 rounded-xl border border-slate-200 dark:border-white/10 text-slate-700 dark:text-slate-300 font-semibold py-2.5 text-sm hover:bg-slate-50 dark:hover:bg-white/5 transition-all disabled:opacity-60">
                  Cancel
                </button>
              </div>
            </form>
          ) : (
            <div>
              {[
                { label: "Full Name", value: user.name },
                { label: "Email", value: user.email },
                { label: "College / University", value: profile.college ?? "—" },
                { label: "Education / Degree", value: profile.education ?? "—" },
                { label: "Graduation Year", value: profile.graduation_year ? String(profile.graduation_year) : "—" },
                { label: "Experience Level", value: profile.experience_level ?? "—" },
              ].map((row, i, arr) => (
                <div key={row.label} className={`flex items-center justify-between px-6 py-4 ${i < arr.length - 1 ? "border-b border-slate-100 dark:border-white/5" : ""}`}>
                  <span className="text-sm text-slate-500 dark:text-slate-400">{row.label}</span>
                  <span className="text-sm font-semibold text-slate-900 dark:text-white">{row.value}</span>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Dev notice */}
        <div className="rounded-xl border border-amber-200 dark:border-amber-900/40 bg-amber-50 dark:bg-amber-900/15 px-5 py-4 text-xs text-amber-700 dark:text-amber-400 leading-relaxed">
          <strong>Development notice:</strong> Authentication is not yet implemented. Your user ID is stored in browser localStorage.
        </div>
      </div>
    </AppShell>
  );
}
