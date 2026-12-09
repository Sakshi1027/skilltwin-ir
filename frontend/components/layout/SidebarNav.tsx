"use client";

import React from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { logoutSession } from "../../services/api";
import { clearDevUserId } from "../../services/devSession";
import {
  LayoutDashboardIcon,
  GitBranchIcon,
  BrainCircuitIcon,
  SearchCheckIcon,
  WrenchIcon,
  RefreshCwIcon,
  TimerIcon,
  Code2Icon,
  MicIcon,
  TargetIcon,
  UserIcon,
  SparklesIcon,
  XIcon,
  LogOutIcon,
} from "../ui/Icons";

export interface NavItem {
  label: string;
  href: string;
  icon: React.ReactNode;
}

export interface NavSection {
  title: string;
  items: NavItem[];
}

export const NAV_SECTIONS: NavSection[] = [
  {
    title: "LEARN",
    items: [
      { label: "Dashboard", href: "/dashboard", icon: <LayoutDashboardIcon /> },
      { label: "Diagnostic", href: "/diagnostic", icon: <SparklesIcon /> },
      { label: "Skill Graph", href: "/skill-graph", icon: <GitBranchIcon /> },
      { label: "Skill Twin", href: "/skill-twin", icon: <BrainCircuitIcon /> },
    ],
  },
  {
    title: "IMPROVE",
    items: [
      { label: "Root Cause", href: "/root-cause", icon: <SearchCheckIcon /> },
      { label: "Remediation", href: "/remediation", icon: <WrenchIcon /> },
      { label: "Reassessment", href: "/reassessment", icon: <RefreshCwIcon /> },
    ],
  },
  {
    title: "PRACTICE",
    items: [
      { label: "Timed Practice", href: "/timed-practice", icon: <TimerIcon /> },
      { label: "Coding", href: "/coding", icon: <Code2Icon /> },
      { label: "Mock Interview", href: "/mock-interview", icon: <MicIcon /> },
    ],
  },
  {
    title: "TRACK",
    items: [
      { label: "Readiness", href: "/readiness", icon: <TargetIcon /> },
      { label: "Profile", href: "/profile", icon: <UserIcon /> },
    ],
  },
];

interface SidebarNavProps {
  userName?: string;
  userRole?: string;
  mobileOpen: boolean;
  onCloseMobile: () => void;
}

function getInitials(name?: string): string {
  if (!name) return "ST";
  const parts = name.trim().split(/\s+/);
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
}

export function SidebarNav({
  userName = "Student",
  userRole = "Interview Prep",
  mobileOpen,
  onCloseMobile,
}: SidebarNavProps) {
  const pathname = usePathname();
  const router = useRouter();

  const handleLogout = async () => {
    await logoutSession();
    clearDevUserId();
    onCloseMobile();
    router.push("/");
  };

  const isActive = (href: string) =>
    pathname === href || (href !== "/dashboard" && pathname?.startsWith(`${href}/`));

  const navContent = (
    <div className="flex flex-col h-full bg-white dark:bg-[#0d1018] border-r border-slate-200/80 dark:border-slate-800/90 w-64">
      {/* Brand */}
      <div className="h-16 px-5 flex items-center justify-between border-b border-slate-100 dark:border-slate-800/80 shrink-0">
        <Link
          href="/dashboard"
          onClick={onCloseMobile}
          className="flex items-center gap-2.5 group focus:outline-none"
        >
          <div className="w-8 h-8 rounded-xl bg-gradient-to-br from-indigo-500 to-violet-600 flex items-center justify-center text-white shadow-sm shadow-indigo-500/30">
            <SparklesIcon className="w-4 h-4" />
          </div>
          <div>
            <span className="font-bold text-base tracking-tight text-slate-900 dark:text-white">
              SkillTwin
            </span>
            <span className="ml-1.5 text-[10px] font-semibold px-1.5 py-0.5 rounded-md bg-indigo-50 text-indigo-600 dark:bg-indigo-950/70 dark:text-indigo-300">
              AI
            </span>
          </div>
        </Link>
        <button
          type="button"
          onClick={onCloseMobile}
          className="lg:hidden p-1.5 rounded-lg text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800"
          aria-label="Close navigation menu"
        >
          <XIcon className="w-5 h-5" />
        </button>
      </div>

      {/* Sections */}
      <nav
        className="flex-1 overflow-y-auto px-3 py-4 space-y-6"
        aria-label="Primary navigation"
      >
        {NAV_SECTIONS.map((section) => (
          <div key={section.title}>
            <p className="px-3 mb-2 text-[11px] font-semibold uppercase tracking-wider text-slate-400 dark:text-slate-500">
              {section.title}
            </p>
            <ul className="space-y-1">
              {section.items.map((item) => {
                const active = isActive(item.href);
                return (
                  <li key={item.href}>
                    <Link
                      href={item.href}
                      onClick={onCloseMobile}
                      aria-current={active ? "page" : undefined}
                      className={`flex items-center gap-3 px-3 py-2 rounded-xl text-sm font-medium transition-all duration-150 focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 ${
                        active
                          ? "bg-indigo-50 text-indigo-700 dark:bg-indigo-950/60 dark:text-indigo-300 shadow-xs"
                          : "text-slate-600 dark:text-slate-400 hover:bg-slate-100/80 dark:hover:bg-slate-800/60 hover:text-slate-900 dark:hover:text-slate-100"
                      }`}
                    >
                      <span
                        className={
                          active
                            ? "text-indigo-600 dark:text-indigo-400"
                            : "text-slate-400 dark:text-slate-500"
                        }
                      >
                        {item.icon}
                      </span>
                      <span className="truncate">{item.label}</span>
                    </Link>
                  </li>
                );
              })}
            </ul>
          </div>
        ))}
      </nav>

      {/* Bottom User Card + Logout */}
      <div className="p-3 border-t border-slate-100 dark:border-slate-800/80 shrink-0 flex items-center gap-2">
        <Link
          href="/profile"
          onClick={onCloseMobile}
          className="flex-1 min-w-0 flex items-center gap-3 p-2 rounded-xl hover:bg-slate-100/80 dark:hover:bg-slate-800/60 transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
        >
          <div className="w-9 h-9 rounded-full bg-gradient-to-br from-indigo-500 to-violet-600 text-white font-bold text-xs flex items-center justify-center shrink-0">
            {getInitials(userName)}
          </div>
          <div className="min-w-0 flex-1">
            <p className="text-sm font-semibold text-slate-900 dark:text-white truncate">
              {userName}
            </p>
            <p className="text-xs text-slate-500 dark:text-slate-400 truncate">
              {userRole}
            </p>
          </div>
        </Link>
        <button
          type="button"
          onClick={handleLogout}
          title="Log out"
          aria-label="Log out"
          className="p-2 rounded-xl text-slate-400 hover:text-rose-600 hover:bg-rose-50 dark:hover:bg-rose-950/50 transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-rose-500 shrink-0"
        >
          <LogOutIcon className="w-4 h-4" />
        </button>
      </div>
    </div>
  );

  return (
    <>
      {/* Desktop persistent sidebar */}
      <aside className="hidden lg:block shrink-0 sticky top-0 h-screen z-30">
        {navContent}
      </aside>

      {/* Mobile slide-over drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div
            className="fixed inset-0 bg-slate-900/50 backdrop-blur-xs"
            onClick={onCloseMobile}
            aria-hidden="true"
          />
          <div className="relative z-10 h-full">{navContent}</div>
        </div>
      )}

      {/* Mobile bottom quick bar */}
      <nav
        aria-label="Mobile quick navigation"
        className="lg:hidden fixed bottom-0 inset-x-0 z-40 bg-white/95 dark:bg-[#0d1018]/95 backdrop-blur-md border-t border-slate-200 dark:border-slate-800 px-2 py-1.5 flex items-center justify-around"
      >
        {[
          { label: "Home", href: "/dashboard", icon: <LayoutDashboardIcon /> },
          { label: "Timed", href: "/timed-practice", icon: <TimerIcon /> },
          { label: "Coding", href: "/coding", icon: <Code2Icon /> },
          { label: "Interview", href: "/mock-interview", icon: <MicIcon /> },
          { label: "Readiness", href: "/readiness", icon: <TargetIcon /> },
        ].map((item) => {
          const active = isActive(item.href);
          return (
            <Link
              key={item.href}
              href={item.href}
              className={`flex flex-col items-center gap-0.5 px-2.5 py-1 rounded-lg text-[11px] font-medium transition-colors ${
                active
                  ? "text-indigo-600 dark:text-indigo-400"
                  : "text-slate-500 dark:text-slate-400"
              }`}
            >
              {item.icon}
              <span>{item.label}</span>
            </Link>
          );
        })}
      </nav>
    </>
  );
}
