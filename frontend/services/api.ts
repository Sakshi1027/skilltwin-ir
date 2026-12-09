/**
 * frontend/services/api.ts
 *
 * Centralised API layer for SkillTwin-IR.
 * All backend communication must go through these functions.
 * Page components must NOT contain raw fetch() calls.
 *
 * Base URL is controlled by the NEXT_PUBLIC_API_URL env variable.
 * Falls back to http://localhost:8000 in local development.
 */

import {
  clearDevUserId,
  getAccessToken,
  getCsrfToken,
  getDevUserId,
  setAuthSession,
  setCsrfToken,
  setDevUserId,
} from "./devSession";

export const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------

export interface User {
  id: number;
  name: string;
  email: string;
  created_at: string;
}

export interface StudentProfile {
  id: number;
  user_id: number;
  education: string | null;
  college: string | null;
  graduation_year: number | null;
  experience_level: string | null;
  created_at: string;
  updated_at: string | null;
}

export interface Role {
  id: number;
  name: string;
  description: string | null;
  created_at: string;
}

export interface StudentRole {
  id: number;
  user_id: number;
  role_id: number;
  is_active: boolean;
  selected_at: string;
}

export interface ApiError {
  detail: string;
}

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

export interface AuthSessionResponse extends User {
  access_token: string;
  csrf_token: string;
  token_type: string;
}

let refreshPromise: Promise<boolean> | null = null;

async function ensureCsrfToken(): Promise<string | null> {
  const existing = getCsrfToken();
  if (existing) return existing;
  try {
    const res = await fetch(`${API_URL}/auth/csrf`, {
      method: "GET",
      credentials: "include",
    });
    if (!res.ok) return null;
    const data = (await res.json()) as { csrf_token?: string };
    if (data.csrf_token) {
      setCsrfToken(data.csrf_token);
      return data.csrf_token;
    }
  } catch {
    // ignore network errors
  }
  return null;
}

export async function refreshAuthSession(): Promise<boolean> {
  if (refreshPromise) return refreshPromise;
  refreshPromise = (async () => {
    try {
      const csrf = await ensureCsrfToken();
      if (!csrf) return false;
      const res = await fetch(`${API_URL}/auth/refresh`, {
        method: "POST",
        credentials: "include",
        headers: { "X-CSRF-Token": csrf },
      });
      if (!res.ok) return false;
      const session = (await res.json()) as AuthSessionResponse;
      setAuthSession(session.id, session.access_token, session.csrf_token);
      return true;
    } catch {
      return false;
    } finally {
      refreshPromise = null;
    }
  })();
  return refreshPromise;
}

export function getAuthHeaders(extraHeaders?: HeadersInit): Headers {
  const headers = new Headers(extraHeaders);
  const token = getAccessToken();
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
    return headers;
  }
  if (process.env.NODE_ENV !== "production") {
    const uid = getDevUserId();
    if (uid && uid > 0) {
      headers.set("X-User-ID", String(uid));
      return headers;
    }
  }
  throw new Error(
    "Authentication required. Please sign in or complete onboarding first."
  );
}

async function authFetch(input: string, init: RequestInit = {}): Promise<Response> {
  if (!getAccessToken()) {
    await refreshAuthSession();
  }
  const headers = getAuthHeaders(init.headers);
  let response = await fetch(input, { ...init, headers, credentials: "include" });
  if (response.status === 401) {
    const refreshed = await refreshAuthSession();
    if (refreshed) {
      const retryHeaders = getAuthHeaders(init.headers);
      response = await fetch(input, { ...init, headers: retryHeaders, credentials: "include" });
    }
  }
  return response;
}

async function handleResponse<T>(response: Response): Promise<T> {
  if (!response.ok) {
    let detail = `HTTP ${response.status}`;
    try {
      const body: ApiError = await response.json();
      detail = body.detail || detail;
    } catch {
      // ignore parse errors
    }
    throw new Error(detail);
  }
  return response.json() as Promise<T>;
}

// ---------------------------------------------------------------------------
// Health
// ---------------------------------------------------------------------------

export async function checkBackendHealth(): Promise<{ status: string } | null> {
  try {
    const response = await fetch(`${API_URL}/health`);
    return handleResponse<{ status: string }>(response);
  } catch (error) {
    console.error("Backend health check failed:", error);
    return null;
  }
}

// ---------------------------------------------------------------------------
// Users
// ---------------------------------------------------------------------------

export async function createUser(payload: {
  name: string;
  email: string;
  password?: string;
}): Promise<User> {
  if (payload.password) {
    const response = await fetch(`${API_URL}/auth/register`, {
      method: "POST",
      credentials: "include",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const session = await handleResponse<AuthSessionResponse>(response);
    setAuthSession(session.id, session.access_token, session.csrf_token);
    return session;
  }
  const response = await fetch(`${API_URL}/users`, {
    method: "POST",
    credentials: "include",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const user = await handleResponse<User>(response);
  setDevUserId(user.id);
  return user;
}

export async function getUser(userId: number): Promise<User> {
  const response = await authFetch(`${API_URL}/users/${userId}`);
  return handleResponse<User>(response);
}

export async function loginByEmail(email: string, password?: string): Promise<User> {
  const response = await fetch(`${API_URL}/auth/login`, {
    method: "POST",
    credentials: "include",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(password ? { email, password } : { email }),
  });
  const session = await handleResponse<AuthSessionResponse>(response);
  if (session.access_token && session.csrf_token) {
    setAuthSession(session.id, session.access_token, session.csrf_token);
  } else {
    setDevUserId(session.id);
  }
  return session;
}

export async function logoutSession(): Promise<void> {
  try {
    const csrf = await ensureCsrfToken();
    if (csrf) {
      await fetch(`${API_URL}/auth/logout`, {
        method: "POST",
        credentials: "include",
        headers: { "X-CSRF-Token": csrf },
      });
    }
  } catch {
    // ignore network errors during logout
  } finally {
    clearDevUserId();
  }
}


// ---------------------------------------------------------------------------
// Profiles
// ---------------------------------------------------------------------------

export async function createProfile(payload: {
  user_id: number;
  education: string;
  college: string;
  graduation_year: number;
  experience_level: string;
}): Promise<StudentProfile> {
  const response = await authFetch(`${API_URL}/profiles`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  return handleResponse<StudentProfile>(response);
}

export async function getProfile(userId: number): Promise<StudentProfile> {
  const response = await authFetch(`${API_URL}/profiles/${userId}`);
  return handleResponse<StudentProfile>(response);
}

export async function updateProfile(
  userId: number,
  payload: {
    name?: string;
    education?: string;
    college?: string;
    graduation_year?: number;
    experience_level?: string;
  }
): Promise<StudentProfile> {
  const response = await authFetch(`${API_URL}/profiles/${userId}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  return handleResponse<StudentProfile>(response);
}

// ---------------------------------------------------------------------------
// Roles
// ---------------------------------------------------------------------------

export async function getRoles(): Promise<Role[]> {
  const response = await fetch(`${API_URL}/roles`);
  return handleResponse<Role[]>(response);
}

export async function getRole(roleId: number): Promise<Role> {
  const response = await fetch(`${API_URL}/roles/${roleId}`);
  return handleResponse<Role>(response);
}

// ---------------------------------------------------------------------------
// Student Roles
// ---------------------------------------------------------------------------

export async function assignRole(
  userId: number,
  roleId: number
): Promise<StudentRole> {
  const response = await authFetch(`${API_URL}/users/${userId}/roles`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ role_id: roleId }),
  });
  return handleResponse<StudentRole>(response);
}

export async function getUserRoles(userId: number): Promise<StudentRole[]> {
  const response = await authFetch(`${API_URL}/users/${userId}/roles`);
  return handleResponse<StudentRole[]>(response);
}

// ---------------------------------------------------------------------------
// Resumes & Skills (Phase 4)
// ---------------------------------------------------------------------------

export interface Resume {
  id: number;
  user_id: number;
  file_name: string;
  uploaded_at: string;
}

export interface UserSkill {
  skill_id: number;
  skill_name: string;
  source: string;
}

export async function uploadResume(
  userId: number,
  file: File
): Promise<Resume> {
  const formData = new FormData();
  formData.append("user_id", String(userId));
  formData.append("file", file);

  const response = await authFetch(`${API_URL}/resumes/`, {
    method: "POST",
    body: formData,
  });
  return handleResponse<Resume>(response);
}

export async function getUserResumes(userId: number): Promise<Resume[]> {
  const response = await authFetch(`${API_URL}/users/${userId}/resumes`);
  return handleResponse<Resume[]>(response);
}

export async function getUserSkills(userId: number): Promise<UserSkill[]> {
  const response = await authFetch(`${API_URL}/users/${userId}/skills`);
  return handleResponse<UserSkill[]>(response);
}

export async function deleteResume(resumeId: number): Promise<void> {
  const response = await authFetch(`${API_URL}/resumes/${resumeId}`, {
    method: "DELETE",
  });
  if (!response.ok) {
    let detail = `HTTP ${response.status}`;
    try {
      const body: ApiError = await response.json();
      detail = body.detail || detail;
    } catch {
      // ignore parse errors
    }
    throw new Error(detail);
  }
}

// ---------------------------------------------------------------------------
// Skills (Phase 5)
// ---------------------------------------------------------------------------

export interface Skill {
  id: number;
  name: string;
  category: string | null;
  description: string | null;
  created_at: string;
}

export async function getSkills(): Promise<Skill[]> {
  const response = await fetch(`${API_URL}/skills`);
  return handleResponse<Skill[]>(response);
}

// ---------------------------------------------------------------------------
// Practice Engine — Questions (Phase 5)
// ---------------------------------------------------------------------------

/**
 * PracticeQuestion intentionally omits correct_answer and explanation.
 * These are never sent to the browser before submission.
 */
export interface PracticeQuestion {
  id: number;
  question_text: string;
  question_type: string;   // "mcq" | "short_answer"
  difficulty: string;      // "easy" | "medium" | "hard"
  options: string[] | null;
  created_at: string;
}

export interface AnswerFeedback {
  is_correct: boolean;
  explanation: string | null;
  correct_answer: string | null;
}

export async function getQuestions(params: {
  skill_id?: number;
  difficulty?: string;
  question_type?: string;
  limit?: number;
}): Promise<PracticeQuestion[]> {
  const url = new URL(`${API_URL}/questions`);
  if (params.skill_id !== undefined) url.searchParams.set("skill_id", String(params.skill_id));
  if (params.difficulty) url.searchParams.set("difficulty", params.difficulty);
  if (params.question_type) url.searchParams.set("question_type", params.question_type);
  if (params.limit !== undefined) url.searchParams.set("limit", String(params.limit));

  const response = await fetch(url.toString());
  return handleResponse<PracticeQuestion[]>(response);
}

export async function submitAnswer(
  questionId: number,
  answerText: string,
  responseTimeSeconds: number
): Promise<AnswerFeedback> {
  const response = await fetch(`${API_URL}/questions/${questionId}/evaluate`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      question_id: questionId,
      answer_text: answerText,
      response_time_seconds: responseTimeSeconds,
    }),
  });
  return handleResponse<AnswerFeedback>(response);
}

// ---------------------------------------------------------------------------
// Practice Engine — Assessment Sessions (Phase 5)
// ---------------------------------------------------------------------------

export interface AssessmentSession {
  id: number;
  user_id: number;
  role_id: number | null;
  assessment_type: string;
  status: string;
  started_at: string;
  completed_at: string | null;
}

export interface PracticeResponse {
  id: number;
  assessment_session_id: number;
  question_id: number;
  is_correct: boolean;
  response_time_seconds: number;
  attempts: number;
  hints_used: number;
  answer_text: string | null;
  submitted_at: string;
}

export async function createPracticeSession(userId: number, questionIds?: number[]): Promise<AssessmentSession> {
  const response = await authFetch(`${API_URL}/assessments`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      user_id: userId,
      assessment_type: "practice",
      status: "in_progress",
      question_ids: questionIds ?? null,
    }),
  });
  return handleResponse<AssessmentSession>(response);
}

export async function completePracticeSession(sessionId: number): Promise<AssessmentSession> {
  const response = await authFetch(`${API_URL}/assessments/${sessionId}/complete`, {
    method: "PATCH",
  });
  return handleResponse<AssessmentSession>(response);
}

export async function storeResponse(
  sessionId: number,
  payload: {
    question_id: number;
    is_correct: boolean;
    response_time_seconds: number;
    answer_text: string;
    attempts?: number;
    hints_used?: number;
  }
): Promise<PracticeResponse> {
  const response = await authFetch(`${API_URL}/assessments/${sessionId}/responses`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ attempts: 1, hints_used: 0, ...payload }),
  });
  return handleResponse<PracticeResponse>(response);
}

export async function getUserAssessments(userId: number): Promise<AssessmentSession[]> {
  const response = await authFetch(`${API_URL}/users/${userId}/assessments`);
  return handleResponse<AssessmentSession[]>(response);
}

// ---------------------------------------------------------------------------
// Skill Twin (Phase 7)
// ---------------------------------------------------------------------------

export interface DimensionResult {
  value:  number | null;
  status: "available" | "insufficient_evidence" | "not_yet_supported";
  note:   string;
}

export interface KnowledgeDimension {
  value:                   number | null;
  uncertainty:             number | null;
  alpha:                   number;
  beta:                    number;
  observed_response_count: number;
  status:                  "available" | "insufficient_evidence" | "not_yet_supported";
  note:                    string;
}

export interface TimeDimension {
  median_response_time_seconds: number | null;
  status: "available" | "insufficient_evidence" | "not_yet_supported";
  note:   string;
}

export interface SkillTwinEntry {
  skill_id:               number;
  skill_name:             string;
  skill_category:         string | null;
  alpha:                  number;
  beta:                   number;
  knowledge_estimate:     number;
  uncertainty:            number;
  observed_response_count:number;
  last_updated_at:        string | null;
  dimensions: {
    knowledge:            KnowledgeDimension;
    time_efficiency:      TimeDimension;
    error_stability:      DimensionResult;
    hint_dependency:      DimensionResult;
    retention:            DimensionResult;
    pressure_performance: DimensionResult;
  };
}

export interface SkillTwinResponse {
  user_id:    number;
  skill_twin: SkillTwinEntry[];
}

export async function getSkillTwin(userId: number): Promise<SkillTwinResponse> {
  const response = await authFetch(`${API_URL}/skill-twin/${userId}`);
  return handleResponse<SkillTwinResponse>(response);
}

export async function recomputeSkillTwin(userId: number): Promise<{ message: string }> {
  const response = await authFetch(`${API_URL}/skill-twin/${userId}/recompute`, { method: "POST" });
  return handleResponse<{ message: string }>(response);
}


export interface DiagnosticStartResponse {
  assessment_session: AssessmentSession;
  questions: PracticeQuestion[];
  total_questions: number;
}

export interface DiagnosticResultSummary {
  total_questions: number;
  correct_count: number;
  incorrect_count: number;
  overall_accuracy: number;
  total_time_seconds: number;
  performance_by_skill: Record<string, { total: number; correct: number; accuracy: number }>;
}

export async function startDiagnostic(userId: number): Promise<DiagnosticStartResponse> {
  const response = await authFetch(`${API_URL}/assessments/diagnostic/start`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ user_id: userId }),
  });
  return handleResponse<DiagnosticStartResponse>(response);
}

export async function getDiagnosticResults(sessionId: number): Promise<DiagnosticResultSummary> {
  const response = await authFetch(`${API_URL}/assessments/${sessionId}/diagnostic/results`);
  return handleResponse<DiagnosticResultSummary>(response);
}

// ---------------------------------------------------------------------------
// Skill Dependency Graph (Phase 8)
// ---------------------------------------------------------------------------

export interface SkillDependencyEdge {
  id: number;
  prerequisite_skill_id: number;
  dependent_skill_id: number;
  relationship_type: string;
  importance: number;
  description: string | null;
  created_at: string | null;
}

export interface SkillGraphNode {
  id: number;
  name: string;
  category: string | null;
  prerequisite_ids: number[];
  dependent_ids: number[];
}

export interface SkillDependencyGraph {
  nodes: SkillGraphNode[];
  edges: SkillDependencyEdge[];
  total_nodes: number;
  total_edges: number;
}

export interface StudentSkillGraphNode {
  skill_id: number;
  skill_name: string;
  category: string | null;
  direct_prerequisite_ids: number[];
  direct_dependent_ids: number[];
  knowledge_estimate: number | null;
  uncertainty: number | null;
  observed_response_count: number;
  evidence_status: "available" | "insufficient_evidence" | "no_state";
}

export interface StudentSkillGraphResponse {
  user_id: number;
  nodes: StudentSkillGraphNode[];
  edges: SkillDependencyEdge[];
  total_nodes: number;
  total_edges: number;
}

export interface GraphValidation {
  is_valid: boolean;
  is_dag: boolean;
  has_cycles: boolean;
  cycles: number[][];
  node_count: number;
  edge_count: number;
  strict_edges_count?: number;
  recommended_edges_count?: number;
  related_edges_count?: number;
  self_loops: any[];
  invalid_edges: any[];
  duplicate_edges: any[];
  validation_errors: string[];
  topological_order: { id: number; name: string; category: string | null }[];
}

export async function getSkillDependencyGraph(options?: { relationship_type?: string; strict_only?: boolean }): Promise<SkillDependencyGraph> {
  const params = new URLSearchParams();
  if (options?.relationship_type) params.append("relationship_type", options.relationship_type);
  if (options?.strict_only) params.append("strict_only", "true");
  const qs = params.toString() ? `?${params.toString()}` : "";
  const response = await fetch(`${API_URL}/skill-dependencies${qs}`);
  return handleResponse<SkillDependencyGraph>(response);
}

export async function getStudentSkillGraph(userId: number, options?: { relationship_type?: string; strict_only?: boolean }): Promise<StudentSkillGraphResponse> {
  const params = new URLSearchParams();
  if (options?.relationship_type) params.append("relationship_type", options.relationship_type);
  if (options?.strict_only) params.append("strict_only", "true");
  const qs = params.toString() ? `?${params.toString()}` : "";
  const response = await authFetch(`${API_URL}/skill-dependencies/student/${userId}${qs}`);
  return handleResponse<StudentSkillGraphResponse>(response);
}

export async function validateSkillGraph(): Promise<GraphValidation> {
  const response = await fetch(`${API_URL}/skill-dependencies/validate`);
  return handleResponse<GraphValidation>(response);
}

export async function getSkillPrerequisites(skillId: number): Promise<Skill[]> {
  const response = await fetch(`${API_URL}/skill-dependencies/${skillId}/prerequisites`);
  return handleResponse<Skill[]>(response);
}

export async function getSkillDependents(skillId: number): Promise<Skill[]> {
  const response = await fetch(`${API_URL}/skill-dependencies/${skillId}/dependents`);
  return handleResponse<Skill[]>(response);
}

export async function getSkillAncestors(skillId: number): Promise<Skill[]> {
  const response = await fetch(`${API_URL}/skill-dependencies/${skillId}/ancestors`);
  return handleResponse<Skill[]>(response);
}

export async function getSkillDescendants(skillId: number): Promise<Skill[]> {
  const response = await fetch(`${API_URL}/skill-dependencies/${skillId}/descendants`);
  return handleResponse<Skill[]>(response);
}

// ---------------------------------------------------------------------------
// Root Cause Analysis (Phase 9)
// ---------------------------------------------------------------------------

export interface RcaPathNode {
  skill_id: number;
  skill_name: string;
}

export interface SkillEvidence {
  skill_id: number;
  skill_name: string;
  category: string | null;
  alpha: number;
  beta: number;
  knowledge_estimate: number | null;
  uncertainty: number | null;
  observed_response_count: number;
  correct_count: number;
  incorrect_count: number;
  classification: string;
  status_note: string;
}

export interface FoundationalGapCandidate {
  skill_id: number;
  skill_name: string;
  category: string | null;
  alpha: number;
  beta: number;
  knowledge_estimate: number;
  uncertainty: number;
  observed_response_count: number;
  correct_count: number;
  incorrect_count: number;
  path: RcaPathNode[];
  path_string: string;
  explanation: string;
}

export interface PrerequisiteEvaluation {
  skill_id: number;
  skill_name: string;
  category: string | null;
  relationship_type: string;
  alpha: number;
  beta: number;
  knowledge_estimate: number | null;
  uncertainty: number | null;
  observed_response_count: number;
  correct_count: number;
  incorrect_count: number;
  classification: string;
  path: RcaPathNode[];
  path_string: string;
  explanation: string;
}

export interface RootCauseAnalysisResponse {
  target_skill: SkillEvidence;
  overall_status: string;
  target_evaluation: string;
  possible_foundational_gaps: FoundationalGapCandidate[];
  prerequisites_evaluated: PrerequisiteEvaluation[];
  strict_ancestor_count: number;
  thresholds: {
    min_responses: number;
    low_knowledge_threshold: number;
    adequate_knowledge_threshold: number;
    max_uncertainty: number;
  };
  summary: string;
  disclaimer: string;
}

export async function getRootCauseAnalysis(
  targetSkillId: number,
  userId: number,
  options?: {
    min_responses?: number;
    low_knowledge_threshold?: number;
    adequate_knowledge_threshold?: number;
    max_uncertainty?: number;
  }
): Promise<RootCauseAnalysisResponse> {
  const params = new URLSearchParams();
  params.append("user_id", String(userId));
  if (options?.min_responses !== undefined) params.append("min_responses", String(options.min_responses));
  if (options?.low_knowledge_threshold !== undefined) params.append("low_knowledge_threshold", String(options.low_knowledge_threshold));
  if (options?.adequate_knowledge_threshold !== undefined) params.append("adequate_knowledge_threshold", String(options.adequate_knowledge_threshold));
  if (options?.max_uncertainty !== undefined) params.append("max_uncertainty", String(options.max_uncertainty));

  const response = await authFetch(`${API_URL}/root-cause/${targetSkillId}?${params.toString()}`);
  return handleResponse<RootCauseAnalysisResponse>(response);
}

// ---------------------------------------------------------------------------
// Personalized Remediation Engine (Phase 10)
// ---------------------------------------------------------------------------

export interface RemediationActivity {
  id: number;
  plan_id: number;
  skill_id: number;
  skill_name: string;
  skill_category: string | null;
  activity_type: string;
  title: string;
  topic: string | null;
  description: string | null;
  priority: string;
  estimated_duration_minutes: number;
  status: string;
  order_index: number;
  question_id: number | null;
  started_at: string | null;
  completed_at: string | null;
  created_at: string | null;
}

export interface RemediationPlan {
  id: number;
  user_id: number;
  target_skill_id: number;
  target_skill_name: string;
  target_skill_category: string | null;
  target_evidence_status?: string | null;
  target_diagnostic_message?: string | null;
  status: string;
  total_activities: number;
  completed_activities: number;
  estimated_duration_minutes: number;
  progress_percentage: number;
  created_at: string | null;
  updated_at: string | null;
  activities: RemediationActivity[];
  methodology_disclaimer: string;
}

export interface RemediationPlanListItem {
  id: number;
  user_id: number;
  target_skill_id: number;
  target_skill_name: string;
  target_skill_category: string | null;
  target_evidence_status?: string | null;
  status: string;
  total_activities: number;
  completed_activities: number;
  progress_percentage: number;
  estimated_duration_minutes: number;
  created_at: string | null;
  updated_at: string | null;
}

export async function createRemediationPlan(
  userId: number,
  targetSkillId: number
): Promise<RemediationPlan> {
  const response = await authFetch(`${API_URL}/api/remediation/plans`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ user_id: userId, target_skill_id: targetSkillId }),
  });
  return handleResponse<RemediationPlan>(response);
}

export async function getRemediationPlans(
  userId: number
): Promise<RemediationPlanListItem[]> {
  const response = await authFetch(`${API_URL}/api/remediation/plans?user_id=${userId}`);
  return handleResponse<RemediationPlanListItem[]>(response);
}

export async function getRemediationPlan(
  planId: number,
  userId: number
): Promise<RemediationPlan> {
  const response = await authFetch(`${API_URL}/api/remediation/plans/${planId}?user_id=${userId}`);
  return handleResponse<RemediationPlan>(response);
}

export async function updateActivityStatus(
  activityId: number,
  status: string,
  userId: number
): Promise<RemediationActivity> {
  const response = await authFetch(`${API_URL}/api/remediation/activities/${activityId}?user_id=${userId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ status }),
  });
  return handleResponse<RemediationActivity>(response);
}

export async function updatePlanStatus(
  planId: number,
  status: string,
  userId: number
): Promise<RemediationPlan> {
  const response = await authFetch(`${API_URL}/api/remediation/plans/${planId}/status?user_id=${userId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ status }),
  });
  return handleResponse<RemediationPlan>(response);
}

// ---------------------------------------------------------------------------
// Reassessment & Progress Tracking (Phase 11)
// ---------------------------------------------------------------------------

export interface SkillComparisonResult {
  skill_id: number;
  skill_name: string;
  skill_category: string | null;
  baseline_estimate: number | null;
  post_estimate: number | null;
  baseline_uncertainty: number | null;
  post_uncertainty: number | null;
  baseline_responses: number;
  post_responses: number;
  reassessment_questions: number;
  reassessment_correct: number;
  reassessment_incorrect: number;
  delta_knowledge_estimate: number | null;
  delta_uncertainty: number | null;
  comparison_status: string;
  interpretation: string;
}

export interface ReassessmentComparisonReport {
  attempt_id: number;
  user_id: number;
  plan_id: number;
  target_skill_id: number;
  target_skill_name: string;
  attempt_number: number;
  overall_comparison_status: string;
  overall_summary: string;
  skills_evaluated: SkillComparisonResult[];
  created_at: string | null;
  completed_at: string | null;
  methodology_disclaimer: string;
}

export interface ReassessmentAttempt {
  id: number;
  user_id: number;
  remediation_plan_id: number;
  assessment_session_id: number;
  target_skill_id: number;
  target_skill_name: string;
  attempt_number: number;
  status: string;
  overall_comparison_status: string;
  created_at: string | null;
  completed_at: string | null;
  questions: PracticeQuestion[];
  total_questions: number;
  answered_questions: number;
  baseline_snapshot: Record<string, any>;
  results_summary: Record<string, any> | null;
}

export interface ReassessmentHistoryItem {
  id: number;
  remediation_plan_id: number;
  assessment_session_id: number;
  target_skill_id: number;
  target_skill_name: string;
  attempt_number: number;
  status: string;
  overall_comparison_status: string;
  total_questions: number;
  created_at: string | null;
  completed_at: string | null;
}

export async function startReassessment(
  planId: number,
  userId: number,
  targetQuestionCount: number = 10
): Promise<ReassessmentAttempt> {
  const response = await authFetch(
    `${API_URL}/api/reassessment/plans/${planId}/start?user_id=${userId}&target_question_count=${targetQuestionCount}`,
    { method: "POST" }
  );
  return handleResponse<ReassessmentAttempt>(response);
}

export async function getReassessment(
  reassessmentId: number,
  userId: number
): Promise<ReassessmentAttempt> {
  const response = await authFetch(`${API_URL}/api/reassessment/${reassessmentId}?user_id=${userId}`);
  return handleResponse<ReassessmentAttempt>(response);
}

export async function submitReassessmentResponse(
  reassessmentId: number,
  userId: number,
  payload: {
    question_id: number;
    answer_text?: string | null;
    response_time_seconds?: number;
    is_answered?: boolean;
  }
): Promise<{
  id: number;
  question_id: number;
  is_correct: boolean;
  is_answered: boolean;
  response_time_seconds: number;
}> {
  const response = await authFetch(`${API_URL}/api/reassessment/${reassessmentId}/responses?user_id=${userId}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  return handleResponse<{
    id: number;
    question_id: number;
    is_correct: boolean;
    is_answered: boolean;
    response_time_seconds: number;
  }>(response);
}

export async function completeReassessment(
  reassessmentId: number,
  userId: number
): Promise<ReassessmentComparisonReport> {
  const response = await authFetch(`${API_URL}/api/reassessment/${reassessmentId}/complete?user_id=${userId}`, {
    method: "POST",
  });
  return handleResponse<ReassessmentComparisonReport>(response);
}

export async function getReassessmentHistory(
  userId: number
): Promise<ReassessmentHistoryItem[]> {
  const response = await authFetch(`${API_URL}/api/reassessment/history?user_id=${userId}`);
  return handleResponse<ReassessmentHistoryItem[]>(response);
}

export async function getReassessmentReport(
  reassessmentId: number,
  userId: number
): Promise<ReassessmentComparisonReport> {
  const response = await authFetch(`${API_URL}/api/reassessment/${reassessmentId}/report?user_id=${userId}`);
  return handleResponse<ReassessmentComparisonReport>(response);
}

// ---------------------------------------------------------------------------
// Phase 12: Timed Practice Types & API
// ---------------------------------------------------------------------------

export interface TimedPracticeSession {
  id: number;
  user_id: number;
  assessment_session_id: number;
  total_duration_seconds: number;
  started_at: string;
  expires_at: string;
  submitted_at: string | null;
  actual_elapsed_seconds: number | null;
  remaining_seconds: number;
  status: "IN_PROGRESS" | "COMPLETED" | "EXPIRED" | "ABANDONED";
  total_questions: number;
  answered_questions: number;
  questions: PracticeQuestion[];
  question_timing_data: Record<string, any>;
  difficulty: string | null;
  skill_ids: number[] | null;
}

export interface TimedPracticeHistoryItem {
  id: number;
  assessment_session_id: number;
  total_duration_seconds: number;
  actual_elapsed_seconds: number | null;
  status: string;
  total_questions: number;
  attempted_questions: number;
  correct_count: number;
  accuracy_percentage: number;
  started_at: string;
  completed_at: string | null;
}

export interface SkillAccuracyTiming {
  skill_id: number;
  skill_name: string;
  total_questions: number;
  attempted: number;
  correct: number;
  accuracy_percentage: number;
  total_time_seconds: number;
  avg_response_time_seconds: number;
}

export interface DifficultyAccuracyTiming {
  difficulty: string;
  total_questions: number;
  attempted: number;
  correct: number;
  accuracy_percentage: number;
  avg_response_time_seconds: number;
}

export interface QuestionTimingItem {
  question_id: number;
  time_spent_seconds: number;
  is_answered: boolean;
  is_correct: boolean | null;
  submitted_at: string | null;
}

export interface TimedPracticeReport {
  session_id: number;
  user_id: number;
  status: string;
  total_duration_seconds: number;
  actual_elapsed_seconds: number;
  total_questions: number;
  questions_attempted: number;
  questions_skipped: number;
  correct_count: number;
  incorrect_count: number;
  accuracy_percentage: number;
  average_response_time_seconds: number;
  median_response_time_seconds: number;
  fastest_response_seconds: number | null;
  slowest_response_seconds: number | null;
  per_skill_performance: SkillAccuracyTiming[];
  per_difficulty_performance: DifficultyAccuracyTiming[];
  per_question_timing: QuestionTimingItem[];
  started_at: string;
  completed_at: string | null;
  methodology_disclaimer: string;
}

export async function startTimedPractice(
  userId: number,
  payload: {
    duration_minutes: number;
    total_questions: number;
    skill_ids?: number[];
    difficulty?: string | null;
  }
): Promise<TimedPracticeSession> {
  const response = await authFetch(`${API_URL}/api/timed-practice/start?user_id=${userId}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  return handleResponse<TimedPracticeSession>(response);
}

export async function getTimedPracticeSession(
  sessionId: number,
  userId: number
): Promise<TimedPracticeSession> {
  const response = await authFetch(`${API_URL}/api/timed-practice/${sessionId}?user_id=${userId}`);
  return handleResponse<TimedPracticeSession>(response);
}

export async function submitTimedPracticeResponse(
  sessionId: number,
  userId: number,
  payload: {
    question_id: number;
    answer_text?: string | null;
    time_spent_seconds: number;
    is_answered?: boolean;
  }
): Promise<{
  id: number;
  question_id: number;
  is_correct: boolean | null;
  is_answered: boolean;
  time_spent_seconds: number;
  submitted_at: string | null;
}> {
  const response = await authFetch(`${API_URL}/api/timed-practice/${sessionId}/responses?user_id=${userId}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  return handleResponse<{
    id: number;
    question_id: number;
    is_correct: boolean | null;
    is_answered: boolean;
    time_spent_seconds: number;
    submitted_at: string | null;
  }>(response);
}

export async function completeTimedPractice(
  sessionId: number,
  userId: number
): Promise<TimedPracticeReport> {
  const response = await authFetch(`${API_URL}/api/timed-practice/${sessionId}/complete?user_id=${userId}`, {
    method: "POST",
  });
  return handleResponse<TimedPracticeReport>(response);
}

export async function getTimedPracticeHistory(
  userId: number
): Promise<TimedPracticeHistoryItem[]> {
  const response = await authFetch(`${API_URL}/api/timed-practice/history?user_id=${userId}`);
  return handleResponse<TimedPracticeHistoryItem[]>(response);
}

export async function getTimedPracticeReport(
  sessionId: number,
  userId: number
): Promise<TimedPracticeReport> {
  const response = await authFetch(`${API_URL}/api/timed-practice/${sessionId}/report?user_id=${userId}`);
  return handleResponse<TimedPracticeReport>(response);
}

// ---------------------------------------------------------------------------
// Phase 13: Coding Environment Types & API
// ---------------------------------------------------------------------------

export interface CodingSkillTag {
  id: number;
  name: string;
  category: string | null;
}

export interface CodingSampleTestCase {
  input: string;
  expected_output: string;
  explanation?: string | null;
}

export interface CodingQuestionListItem {
  id: number;
  title: string;
  slug: string;
  difficulty: "easy" | "medium" | "hard" | string;
  supported_languages: string[];
  skills: CodingSkillTag[];
  time_limit_seconds: number;
  memory_limit_mb: number;
  is_active: boolean;
}

export interface CodingQuestionDetail extends CodingQuestionListItem {
  description: string;
  constraints: string | null;
  input_format: string | null;
  output_format: string | null;
  sample_test_cases: CodingSampleTestCase[];
  starter_code: Record<string, string>;
  created_at?: string | null;
}

export interface CodingSampleTestResult {
  case_index: number;
  passed: boolean;
  status: string;
  input: string;
  expected_output: string;
  actual_output: string;
  stderr: string | null;
  execution_time_ms: number;
}

export interface CodingRunResponse {
  question_id: number;
  language: string;
  status: string;
  passed_tests: number;
  failed_tests: number;
  total_tests: number;
  execution_time_ms: number | null;
  memory_used_kb: number | null;
  compile_output: string | null;
  runtime_output: string | null;
  sample_results: CodingSampleTestResult[];
}

export interface CodingSubmissionRead {
  id: number;
  user_id: number;
  coding_question_id: number;
  question_title: string | null;
  language: string;
  source_code: string;
  status: string;
  passed_tests: number;
  failed_tests: number;
  total_tests: number;
  execution_time_ms: number | null;
  memory_used_kb: number | null;
  compile_output: string | null;
  runtime_output: string | null;
  skill_ids: number[];
  evaluation_metadata: Record<string, unknown>;
  skill_twin_processed: boolean;
  skill_twin_eligible: boolean;
  submitted_at: string;
}

export interface CodingSubmissionHistoryItem {
  id: number;
  coding_question_id: number;
  question_title: string;
  difficulty: string;
  language: string;
  status: string;
  passed_tests: number;
  failed_tests: number;
  total_tests: number;
  execution_time_ms: number | null;
  memory_used_kb: number | null;
  skill_twin_eligible: boolean;
  submitted_at: string;
}

export interface CodingLanguagesResponse {
  supported_languages: string[];
  sandbox_available: boolean;
  details: Record<string, boolean>;
}

export async function getCodingLanguages(): Promise<CodingLanguagesResponse> {
  const response = await fetch(`${API_URL}/api/coding/languages`);
  return handleResponse<CodingLanguagesResponse>(response);
}

export async function getCodingQuestions(filters?: {
  difficulty?: string;
  language?: string;
  skill_id?: number;
}): Promise<CodingQuestionListItem[]> {
  const params = new URLSearchParams();
  if (filters?.difficulty) params.set("difficulty", filters.difficulty);
  if (filters?.language) params.set("language", filters.language);
  if (filters?.skill_id) params.set("skill_id", String(filters.skill_id));
  const qs = params.toString() ? `?${params.toString()}` : "";
  const response = await fetch(`${API_URL}/api/coding/questions${qs}`);
  return handleResponse<CodingQuestionListItem[]>(response);
}

export async function getCodingQuestionDetail(questionId: number): Promise<CodingQuestionDetail> {
  const response = await fetch(`${API_URL}/api/coding/questions/${questionId}`);
  return handleResponse<CodingQuestionDetail>(response);
}

export async function runCodingSample(
  userId: number,
  payload: { question_id: number; language: string; source_code: string }
): Promise<CodingRunResponse> {
  const response = await authFetch(`${API_URL}/api/coding/run?user_id=${userId}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  return handleResponse<CodingRunResponse>(response);
}

export async function submitCodingSolution(
  userId: number,
  payload: { question_id: number; language: string; source_code: string; idempotency_key: string }
): Promise<CodingSubmissionRead> {
  const response = await authFetch(`${API_URL}/api/coding/submit?user_id=${userId}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  return handleResponse<CodingSubmissionRead>(response);
}

export async function getCodingSubmissionHistory(
  userId: number,
  questionId?: number
): Promise<CodingSubmissionHistoryItem[]> {
  const qs = questionId ? `&question_id=${questionId}` : "";
  const response = await authFetch(`${API_URL}/api/coding/submissions/history?user_id=${userId}${qs}`);
  return handleResponse<CodingSubmissionHistoryItem[]>(response);
}

export async function getCodingSubmissionDetail(
  submissionId: number,
  userId: number
): Promise<CodingSubmissionRead> {
  const response = await authFetch(`${API_URL}/api/coding/submissions/${submissionId}?user_id=${userId}`);
  return handleResponse<CodingSubmissionRead>(response);
}

// ---------------------------------------------------------------------------
// Phase 14: Mock Interview Types & API
// ---------------------------------------------------------------------------

export interface InterviewQuestionPublic {
  interview_question_id: number;
  question_id: number;
  sequence_number: number;
  question_text: string;
  question_type: string;
  difficulty: string;
  skill_names: string[];
  is_submitted: boolean;
  submitted_answer_text: string | null;
  evaluation_status: string | null;
  score: number | null;
  max_score: number | null;
  feedback: Record<string, unknown> | null;
}

export interface InterviewAnswerRead {
  id: number;
  interview_id: number;
  interview_question_id: number;
  answer_text: string | null;
  is_answered: boolean;
  submitted_at: string;
  evaluation_status: string;
  score: number | null;
  max_score: number;
  feedback: Record<string, unknown>;
  evaluation_metadata: Record<string, unknown>;
  skill_twin_eligible: boolean;
  skill_twin_processed: boolean;
}

export interface MockInterviewSession {
  id: number;
  user_id: number;
  role_id: number | null;
  role_name: string | null;
  interview_type: string;
  difficulty: string;
  total_questions: number;
  answered_count: number;
  duration_minutes: number;
  started_at: string;
  expires_at: string;
  completed_at: string | null;
  remaining_seconds: number;
  status: "IN_PROGRESS" | "COMPLETED" | "EXPIRED" | string;
  overall_score: number | null;
  max_possible_score: number | null;
  questions: InterviewQuestionPublic[];
}

export interface MockInterviewHistoryItem {
  id: number;
  role_id: number | null;
  role_name: string | null;
  interview_type: string;
  difficulty: string;
  total_questions: number;
  answered_count: number;
  duration_minutes: number;
  status: string;
  overall_score: number | null;
  max_possible_score: number | null;
  started_at: string;
  completed_at: string | null;
}

export interface ReportQuestionEvaluation {
  sequence_number: number;
  interview_question_id: number;
  question_id: number;
  question_text: string;
  difficulty: string;
  skill_names: string[];
  answer_text: string | null;
  is_answered: boolean;
  evaluation_status: string;
  score: number | null;
  max_score: number;
  feedback: Record<string, unknown>;
}

export interface MockInterviewReport {
  interview_id: number;
  user_id: number;
  role_id: number | null;
  role_name: string | null;
  interview_type: string;
  difficulty: string;
  status: string;
  duration_minutes: number;
  actual_duration_seconds: number;
  total_questions: number;
  answered_count: number;
  unanswered_count: number;
  assessable_count: number;
  insufficient_evidence_count: number;
  overall_score: number | null;
  max_possible_score: number | null;
  score_percentage: number | null;
  score_justification: string;
  strengths: string[];
  weak_areas: string[];
  suggested_next_steps: string[];
  skill_observations: Array<{
    skill_name: string;
    questions_count: number;
    assessable_count: number;
    average_score: number | null;
  }>;
  per_question_evaluations: ReportQuestionEvaluation[];
  started_at: string;
  completed_at: string | null;
}

export async function startMockInterview(
  userId: number,
  payload: {
    role_id: number;
    interview_type: string;
    difficulty: string;
    total_questions: number;
    duration_minutes: number;
  }
): Promise<MockInterviewSession> {
  const response = await authFetch(`${API_URL}/api/mock-interviews/start?user_id=${userId}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  return handleResponse<MockInterviewSession>(response);
}

export async function listMockInterviews(userId: number): Promise<MockInterviewHistoryItem[]> {
  const response = await authFetch(`${API_URL}/api/mock-interviews?user_id=${userId}`);
  return handleResponse<MockInterviewHistoryItem[]>(response);
}

export async function getMockInterviewSession(
  interviewId: number,
  userId: number
): Promise<MockInterviewSession> {
  const response = await authFetch(`${API_URL}/api/mock-interviews/${interviewId}?user_id=${userId}`);
  return handleResponse<MockInterviewSession>(response);
}

export async function submitMockInterviewAnswer(
  interviewId: number,
  userId: number,
  payload: { interview_question_id: number; answer_text: string | null; is_answered?: boolean }
): Promise<InterviewAnswerRead> {
  const response = await authFetch(`${API_URL}/api/mock-interviews/${interviewId}/answers?user_id=${userId}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  return handleResponse<InterviewAnswerRead>(response);
}

export async function completeMockInterview(
  interviewId: number,
  userId: number
): Promise<MockInterviewReport> {
  const response = await authFetch(`${API_URL}/api/mock-interviews/${interviewId}/complete?user_id=${userId}`, {
    method: "POST",
  });
  return handleResponse<MockInterviewReport>(response);
}

export async function getMockInterviewReport(
  interviewId: number,
  userId: number
): Promise<MockInterviewReport> {
  const response = await authFetch(`${API_URL}/api/mock-interviews/${interviewId}/report?user_id=${userId}`);
  return handleResponse<MockInterviewReport>(response);
}

// ---------------------------------------------------------------------------
// Phase 15: Readiness Prediction Types & API
// ---------------------------------------------------------------------------

export interface PrerequisiteGapDetail {
  prerequisite_skill_id: number;
  prerequisite_skill_name: string;
  knowledge_estimate: number | null;
  uncertainty: number | null;
  observed_responses: number;
  reason: string;
}

export interface SkillReadinessItem {
  skill_id: number;
  skill_name: string;
  category: string | null;
  importance: number;
  required_level: number;
  classification:
    | "DEMONSTRATED"
    | "NEEDS_IMPROVEMENT"
    | "INSUFFICIENT_EVIDENCE"
    | "NOT_ASSESSED"
    | "PREREQUISITE_GAP"
    | string;
  knowledge_estimate: number | null;
  uncertainty: number | null;
  observed_responses: number;
  resume_detected: boolean;
  coding_attempts: number;
  coding_accepted: number;
  prerequisite_gaps: PrerequisiteGapDetail[];
  explanation: string;
}

export interface ReadinessAssessmentResponse {
  user_id: number;
  role_id: number;
  role_name: string;
  readiness_status: "READY" | "DEVELOPING" | "NOT_READY" | "PARTIAL_EVIDENCE" | "INSUFFICIENT_EVIDENCE" | string;
  assessed_skill_readiness: number | null;
  readiness_estimate: number | null;
  evidence_coverage_pct: number;
  confidence_level: "HIGH" | "MODERATE" | "LOW" | "INSUFFICIENT" | string;
  average_uncertainty: number | null;
  total_required_skills: number;
  demonstrated_count: number;
  needs_improvement_count: number;
  insufficient_evidence_count: number;
  not_assessed_count: number;
  prerequisite_gap_count: number;
  skill_breakdown: SkillReadinessItem[];
  foundational_gaps: PrerequisiteGapDetail[];
  explanations: string[];
  recommended_actions: Array<{
    action_type: string;
    skill_id: number | null;
    skill_name: string | null;
    title: string;
    description: string;
    route: string;
  }>;
  mock_interview_signal: {
    completed_interviews: number;
    average_score_percentage: number | null;
    note: string;
  };
  reassessment_signal: {
    total_attempts: number;
    latest_outcome: string | null;
    latest_delta: number | null;
  };
  methodology_disclaimer: string;
}

export async function getRoleReadiness(
  userId: number,
  roleId: number
): Promise<ReadinessAssessmentResponse> {
  const response = await authFetch(`${API_URL}/api/readiness/${userId}/${roleId}`);
  return handleResponse<ReadinessAssessmentResponse>(response);
}





