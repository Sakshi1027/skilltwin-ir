/**
 * frontend/services/devSession.ts
 *
 * TEMPORARY DEVELOPMENT UTILITY — NOT FOR PRODUCTION
 *
 * Stores the current user's ID in browser localStorage during development.
 * This is a convenience mechanism for Phase 3 only and does NOT constitute
 * authentication. It will be replaced by proper auth in a future phase.
 *
 * Key: "skilltwin_user_id"
 */

const USER_ID_KEY = "skilltwin_user_id";

/**
 * Persist the current dev user ID in localStorage.
 * Call this immediately after a successful user creation.
 */
export function setDevUserId(userId: number): void {
  if (typeof window !== "undefined") {
    localStorage.setItem(USER_ID_KEY, String(userId));
  }
}

/**
 * Retrieve the stored dev user ID from localStorage.
 * Returns null if not set or not in a browser context.
 */
export function getDevUserId(): number | null {
  if (typeof window === "undefined") return null;
  const raw = localStorage.getItem(USER_ID_KEY);
  if (!raw) return null;
  const parsed = parseInt(raw, 10);
  return isNaN(parsed) ? null : parsed;
}

/**
 * Clear the stored dev user ID (e.g., on sign-out / reset).
 */
export function clearDevUserId(): void {
  if (typeof window !== "undefined") {
    localStorage.removeItem(USER_ID_KEY);
  }
}
