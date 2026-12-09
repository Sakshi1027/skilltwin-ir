/**
 * frontend/services/devSession.ts
 *
 * Session state manager for SkillTwin-IR (Phase 19B).
 *
 * Security model:
 * - Short-lived 15-minute access JWT and CSRF token are stored in MEMORY ONLY
 *   (never in localStorage or sessionStorage).
 * - Long-lived refresh token is held in an HttpOnly cookie managed by the backend.
 * - localStorage fallback for user ID is restricted to non-production dev mode.
 */

const USER_ID_KEY = "skilltwin_user_id";

let inMemoryAccessToken: string | null = null;
let inMemoryCsrfToken: string | null = null;
let inMemoryUserId: number | null = null;

export function setAuthSession(
  userId: number,
  accessToken: string,
  csrfToken: string
): void {
  inMemoryUserId = userId;
  inMemoryAccessToken = accessToken;
  inMemoryCsrfToken = csrfToken;
  if (typeof window !== "undefined" && process.env.NODE_ENV !== "production") {
    localStorage.setItem(USER_ID_KEY, String(userId));
  }
}

export function getAccessToken(): string | null {
  return inMemoryAccessToken;
}

export function getCsrfToken(): string | null {
  return inMemoryCsrfToken;
}

export function setCsrfToken(token: string | null): void {
  inMemoryCsrfToken = token;
}

export function setDevUserId(userId: number): void {
  inMemoryUserId = userId;
  if (typeof window !== "undefined" && process.env.NODE_ENV !== "production") {
    localStorage.setItem(USER_ID_KEY, String(userId));
  }
}

export function getDevUserId(): number | null {
  if (inMemoryUserId !== null && inMemoryUserId > 0) {
    return inMemoryUserId;
  }
  if (typeof window === "undefined" || process.env.NODE_ENV === "production") {
    return null;
  }
  const raw = localStorage.getItem(USER_ID_KEY);
  if (!raw) return null;
  const parsed = parseInt(raw, 10);
  return isNaN(parsed) ? null : parsed;
}

export function clearDevUserId(): void {
  inMemoryUserId = null;
  inMemoryAccessToken = null;
  inMemoryCsrfToken = null;
  if (typeof window !== "undefined") {
    localStorage.removeItem(USER_ID_KEY);
  }
}
