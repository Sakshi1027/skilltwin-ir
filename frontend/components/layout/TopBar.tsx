"use client";

import React, { useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import {
  BellIcon,
  FlameIcon,
  LogOutIcon,
  MenuIcon,
  MoonIcon,
  SearchIcon,
  SunIcon,
} from "../ui/Icons";
import { clearDevUserId } from "../../services/devSession";
import { useTheme } from "../theme/ThemeProvider";
import { NAV_SECTIONS } from "./SidebarNav";

export interface TopBarNotification {
  id: string;
  title: string;
  detail: string;
  href: string;
}

interface TopBarProps {
  onOpenMobileMenu: () => void;
  streakDays?: number;
  notifications?: TopBarNotification[];
}

export function TopBar({
  onOpenMobileMenu,
  streakDays = 0,
  notifications = [],
}: TopBarProps) {
  const router = useRouter();
  const { theme, toggleTheme } = useTheme();
  const [query, setQuery] = useState("");
  const [searchFocused, setSearchFocused] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);

  const allRoutes = useMemo(
    () =>
      NAV_SECTIONS.flatMap((sec) =>
        sec.items.map((item) => ({ ...item, section: sec.title }))
      ).concat([
        { label: "Diagnostic Assessment", href: "/diagnostic", icon: null, section: "ASSESS" },
        { label: "Skill Practice", href: "/practice", icon: null, section: "PRACTICE" },
      ]),
    []
  );

  const filteredRoutes = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return [];
    return allRoutes.filter(
      (r) =>
        r.label.toLowerCase().includes(q) ||
        r.section.toLowerCase().includes(q)
    );
  }, [query, allRoutes]);

  return (
    <header className="sticky top-0 z-20 h-16 bg-white/85 dark:bg-[#0d1018]/85 backdrop-blur-md border-b border-slate-200/80 dark:border-slate-800/90 px-4 sm:px-6 flex items-center justify-between gap-4">
      {/* Left: mobile menu + search */}
      <div className="flex items-center gap-3 flex-1 max-w-md">
        <button
          type="button"
          onClick={onOpenMobileMenu}
          className="lg:hidden p-2 rounded-xl border border-slate-200 dark:border-slate-800 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800"
          aria-label="Open navigation menu"
        >
          <MenuIcon className="w-5 h-5" />
        </button>

        <div className="relative flex-1">
          <SearchIcon className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
          <input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onFocus={() => setSearchFocused(true)}
            onBlur={() => setTimeout(() => setSearchFocused(false), 150)}
            placeholder="Jump to page or practice..."
            aria-label="Quick navigation search"
            className="w-full h-9 pl-9 pr-3 rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-[#141926] text-sm text-slate-900 dark:text-slate-100 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-indigo-500/50 focus:border-indigo-500 transition-all"
          />
          {searchFocused && filteredRoutes.length > 0 && (
            <div className="absolute left-0 right-0 mt-1.5 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#111520] shadow-lg py-1.5 z-50">
              {filteredRoutes.slice(0, 6).map((route) => (
                <button
                  key={route.href}
                  type="button"
                  onMouseDown={(e) => {
                    e.preventDefault();
                    setQuery("");
                    router.push(route.href);
                  }}
                  className="w-full px-3.5 py-2 text-left text-sm flex items-center justify-between hover:bg-slate-50 dark:hover:bg-slate-800/70 text-slate-800 dark:text-slate-200"
                >
                  <span>{route.label}</span>
                  <span className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                    {route.section}
                  </span>
                </button>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Right: streak, notifications, theme toggle */}
      <div className="flex items-center gap-2 sm:gap-3">
        <div
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-amber-50 dark:bg-amber-950/50 border border-amber-200/80 dark:border-amber-800/60 text-amber-700 dark:text-amber-300 text-xs font-semibold"
          title="Current practice streak"
          aria-label={`Practice streak: ${streakDays} days`}
        >
          <FlameIcon className="w-3.5 h-3.5 text-amber-500" />
          <span className="tabular-nums">{streakDays}d</span>
        </div>

        {/* Notifications */}
        <div className="relative">
          <button
            type="button"
            onClick={() => setNotifOpen((prev) => !prev)}
            className="relative p-2 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#141926] text-slate-600 dark:text-slate-300 hover:bg-slate-50 dark:hover:bg-slate-800 transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
            aria-label="Notifications"
            aria-expanded={notifOpen}
          >
            <BellIcon className="w-4 h-4" />
            {notifications.length > 0 && (
              <span className="absolute top-1.5 right-1.5 w-2 h-2 rounded-full bg-indigo-500" />
            )}
          </button>

          {notifOpen && (
            <div className="absolute right-0 mt-2 w-72 sm:w-80 rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#111520] shadow-xl p-3 z-50">
              <div className="flex items-center justify-between px-2 pb-2 border-b border-slate-100 dark:border-slate-800">
                <span className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                  Notifications
                </span>
                <button
                  type="button"
                  onClick={() => setNotifOpen(false)}
                  className="text-xs text-indigo-600 dark:text-indigo-400 font-medium"
                >
                  Close
                </button>
              </div>
              {notifications.length === 0 ? (
                <p className="text-xs text-slate-500 dark:text-slate-400 p-3 text-center">
                  You&apos;re all caught up. Start a practice session to keep momentum!
                </p>
              ) : (
                <div className="mt-2 space-y-1.5 max-h-64 overflow-y-auto">
                  {notifications.map((n) => (
                    <button
                      key={n.id}
                      type="button"
                      onClick={() => {
                        setNotifOpen(false);
                        router.push(n.href);
                      }}
                      className="w-full text-left p-2.5 rounded-xl hover:bg-slate-50 dark:hover:bg-slate-800/70 transition-colors"
                    >
                      <p className="text-xs font-semibold text-slate-900 dark:text-white">
                        {n.title}
                      </p>
                      <p className="text-[11px] text-slate-500 dark:text-slate-400 mt-0.5">
                        {n.detail}
                      </p>
                    </button>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>

        {/* Dark mode toggle */}
        <button
          type="button"
          onClick={toggleTheme}
          className="p-2 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#141926] text-slate-600 dark:text-slate-300 hover:bg-slate-50 dark:hover:bg-slate-800 transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
          aria-label={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
          title={theme === "dark" ? "Light mode" : "Dark mode"}
        >
          {theme === "dark" ? (
            <SunIcon className="w-4 h-4 text-amber-400" />
          ) : (
            <MoonIcon className="w-4 h-4" />
          )}
        </button>

        {/* Logout */}
        <button
          type="button"
          onClick={() => {
            clearDevUserId();
            router.push("/");
          }}
          className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#141926] text-xs font-semibold text-slate-600 dark:text-slate-300 hover:text-rose-600 dark:hover:text-rose-400 hover:border-rose-200 dark:hover:border-rose-900/60 hover:bg-rose-50/70 dark:hover:bg-rose-950/30 transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-rose-500"
          aria-label="Log out and return to landing page"
          title="Log out"
        >
          <LogOutIcon className="w-3.5 h-3.5" />
          <span className="hidden sm:inline">Log out</span>
        </button>
      </div>
    </header>
  );
}
