"use client";

import React, { useEffect, useState } from "react";
import { SidebarNav } from "./SidebarNav";
import { TopBar, TopBarNotification } from "./TopBar";
import { getUser, refreshAuthSession } from "../../services/api";
import { getDevUserId } from "../../services/devSession";

interface AppShellProps {
  children: React.ReactNode;
  userName?: string;
  userRole?: string;
  streakDays?: number;
  notifications?: TopBarNotification[];
  fullBleed?: boolean;
}

export function AppShell({
  children,
  userName: propUserName,
  userRole = "Interview Prep",
  streakDays = 0,
  notifications = [],
  fullBleed = false,
}: AppShellProps) {
  const [mobileOpen, setMobileOpen] = useState(false);
  const [fetchedName, setFetchedName] = useState<string | undefined>(undefined);

  useEffect(() => {
    if (propUserName) return;
    let active = true;
    (async () => {
      let uid = getDevUserId();
      if (!uid) {
        const ok = await refreshAuthSession();
        if (ok) uid = getDevUserId();
      }
      if (!uid || !active) return;
      getUser(uid)
        .then((u) => {
          if (active) setFetchedName(u.name);
        })
        .catch(() => {
          // ignore in shell fallback
        });
    })();
    return () => {
      active = false;
    };
  }, [propUserName]);

  return (
    <div className="min-h-screen flex bg-slate-50 dark:bg-[#090b10] text-slate-900 dark:text-slate-100">
      <SidebarNav
        userName={propUserName ?? fetchedName ?? "Student"}
        userRole={userRole}
        mobileOpen={mobileOpen}
        onCloseMobile={() => setMobileOpen(false)}
      />
      <div className="flex-1 min-w-0 flex flex-col">
        <TopBar
          onOpenMobileMenu={() => setMobileOpen(true)}
          streakDays={streakDays}
          notifications={notifications}
        />
        <main
          className={
            fullBleed
              ? "flex-1 pb-20 lg:pb-0"
              : "flex-1 w-full max-w-[1400px] mx-auto px-4 sm:px-6 lg:px-8 py-6 sm:py-8 pb-24 lg:pb-10"
          }
        >
          {children}
        </main>
      </div>
    </div>
  );
}
