"use client";

import { useEffect, useState, useCallback, useRef } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import Editor from "@monaco-editor/react";
import { getDevUserId } from "../../../services/devSession";
import {
  getCodingLanguages,
  getCodingQuestionDetail,
  getCodingSubmissionHistory,
  getCodingSubmissionDetail,
  runCodingSample,
  submitCodingSolution,
  CodingQuestionDetail,
  CodingRunResponse,
  CodingSubmissionRead,
  CodingSubmissionHistoryItem,
} from "../../../services/api";
import { AppShell } from "../../../components/layout/AppShell";

const MONACO_LANGUAGE_MAP: Record<string, string> = {
  python: "python",
  cpp: "cpp",
  java: "java",
};

const LANGUAGE_LABELS: Record<string, string> = {
  python: "Python 3",
  cpp: "C++17",
  java: "Java 21",
};

const DIFF_BADGE: Record<string, string> = {
  easy: "bg-emerald-50 dark:bg-emerald-900/30 text-emerald-700 dark:text-emerald-300 border-emerald-200 dark:border-emerald-800",
  medium: "bg-amber-50 dark:bg-amber-900/30 text-amber-700 dark:text-amber-300 border-amber-200 dark:border-amber-800",
  hard: "bg-rose-50 dark:bg-rose-900/30 text-rose-700 dark:text-rose-300 border-rose-200 dark:border-rose-800",
};

const STATUS_BADGE: Record<string, string> = {
  PENDING: "bg-indigo-100 dark:bg-indigo-900/30 text-indigo-800 dark:text-indigo-300 border-indigo-300 dark:border-indigo-700",
  ACCEPTED: "bg-emerald-100 dark:bg-emerald-900/30 text-emerald-800 dark:text-emerald-300 border-emerald-300 dark:border-emerald-700",
  WRONG_ANSWER: "bg-rose-100 dark:bg-rose-900/30 text-rose-800 dark:text-rose-300 border-rose-300 dark:border-rose-700",
  COMPILATION_ERROR: "bg-amber-100 dark:bg-amber-900/30 text-amber-800 dark:text-amber-300 border-amber-300 dark:border-amber-700",
  RUNTIME_ERROR: "bg-orange-100 dark:bg-orange-900/30 text-orange-800 dark:text-orange-300 border-orange-300 dark:border-orange-700",
  TIME_LIMIT_EXCEEDED: "bg-purple-100 dark:bg-purple-900/30 text-purple-800 dark:text-purple-300 border-purple-300 dark:border-purple-700",
  MEMORY_LIMIT_EXCEEDED: "bg-fuchsia-100 dark:bg-fuchsia-900/30 text-fuchsia-800 dark:text-fuchsia-300 border-fuchsia-300 dark:border-fuchsia-700",
  INTERNAL_ERROR: "bg-slate-200 dark:bg-white/10 text-slate-800 dark:text-slate-300 border-slate-300 dark:border-white/20",
};

export default function CodingWorkspacePage() {
  const params = useParams();
  const router = useRouter();
  const questionId = Number(params.questionId);

  const [question, setQuestion] = useState<CodingQuestionDetail | null>(null);
  const [availableLangs, setAvailableLangs] = useState<string[]>(["python", "cpp", "java"]);
  const [language, setLanguage] = useState<string>("python");
  const [codeByLang, setCodeByLang] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const [running, setRunning] = useState<boolean>(false);
  const [submitting, setSubmitting] = useState<boolean>(false);
  const [actionError, setActionError] = useState<string | null>(null);

  const [runResult, setRunResult] = useState<CodingRunResponse | null>(null);
  const [submitResult, setSubmitResult] = useState<CodingSubmissionRead | null>(null);
  const [recentHistory, setRecentHistory] = useState<CodingSubmissionHistoryItem[]>([]);

  const pendingIdempotencyKeyRef = useRef<string | null>(null);

  const [activeLeftTab, setActiveLeftTab] = useState<"description" | "submissions">("description");
  const [activeBottomTab, setActiveBottomTab] = useState<"samples" | "output" | "submission">("samples");

  const loadWorkspace = useCallback(async () => {
    const uid = getDevUserId();
    if (!uid) {
      router.push("/login");
      return;
    }

    setLoading(true);
    setError(null);
    try {
      const [qData, langRes, histRes] = await Promise.all([
        getCodingQuestionDetail(questionId),
        getCodingLanguages().catch(() => null),
        getCodingSubmissionHistory(uid, questionId).catch(() => []),
      ]);

      setQuestion(qData);
      setRecentHistory(histRes);

      const execLangs =
        langRes && langRes.supported_languages.length > 0
          ? qData.supported_languages.filter((l) => langRes.supported_languages.includes(l))
          : qData.supported_languages;

      const finalLangs = execLangs.length > 0 ? execLangs : qData.supported_languages;
      setAvailableLangs(finalLangs);

      const initialLang = finalLangs[0] || "python";
      setLanguage(initialLang);

      const restored: Record<string, string> = {};
      for (const l of qData.supported_languages) {
        const storageKey = `skilltwin_code_${questionId}_${l}`;
        const saved = typeof window !== "undefined" ? sessionStorage.getItem(storageKey) : null;
        restored[l] = saved !== null ? saved : (qData.starter_code[l] || "");
      }
      setCodeByLang(restored);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load coding problem");
    } finally {
      setLoading(false);
    }
  }, [questionId, router]);

  useEffect(() => {
    if (!Number.isNaN(questionId)) {
      loadWorkspace();
    }
  }, [questionId, loadWorkspace]);

  const currentCode = codeByLang[language] ?? "";

  const handleCodeChange = (val: string | undefined) => {
    const updated = val ?? "";
    pendingIdempotencyKeyRef.current = null;
    setCodeByLang((prev) => ({ ...prev, [language]: updated }));
    if (typeof window !== "undefined") {
      sessionStorage.setItem(`skilltwin_code_${questionId}_${language}`, updated);
    }
  };

  const handleResetCode = () => {
    if (!question) return;
    pendingIdempotencyKeyRef.current = null;
    const starter = question.starter_code[language] || "";
    setCodeByLang((prev) => ({ ...prev, [language]: starter }));
    if (typeof window !== "undefined") {
      sessionStorage.removeItem(`skilltwin_code_${questionId}_${language}`);
    }
  };

  const handleRun = async () => {
    const uid = getDevUserId();
    if (!uid || !question || running || submitting) return;

    setRunning(true);
    setActionError(null);
    setRunResult(null);

    try {
      const res = await runCodingSample(uid, {
        question_id: question.id,
        language,
        source_code: currentCode,
      });
      setRunResult(res);
      setActiveBottomTab(res.compile_output || res.runtime_output ? "output" : "samples");
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Sample run failed");
      setActiveBottomTab("output");
    } finally {
      setRunning(false);
    }
  };

  const handleSubmit = async () => {
    const uid = getDevUserId();
    if (!uid || !question || running || submitting) return;

    if (!pendingIdempotencyKeyRef.current) {
      pendingIdempotencyKeyRef.current =
        typeof crypto !== "undefined" && typeof crypto.randomUUID === "function"
          ? crypto.randomUUID()
          : `sub_${Date.now()}_${Math.random().toString(36).slice(2, 12)}`;
    }
    const idempotencyKey = pendingIdempotencyKeyRef.current;

    setSubmitting(true);
    setActionError(null);
    setSubmitResult(null);

    try {
      let res = await submitCodingSolution(uid, {
        question_id: question.id,
        language,
        source_code: currentCode,
        idempotency_key: idempotencyKey,
      });
      setSubmitResult(res);
      setActiveBottomTab("submission");

      if (res.status === "PENDING") {
        for (let attempt = 0; attempt < 30; attempt++) {
          await new Promise((r) => setTimeout(r, 1000));
          const polled = await getCodingSubmissionDetail(res.id, uid);
          res = polled;
          setSubmitResult(polled);
          if (polled.status !== "PENDING") break;
        }
      }

      pendingIdempotencyKeyRef.current = null;
      const updatedHist = await getCodingSubmissionHistory(uid, question.id).catch(() => []);
      setRecentHistory(updatedHist);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Submission failed";
      if (msg.toLowerCase().includes("conflict") || msg.toLowerCase().includes("already been used")) {
        pendingIdempotencyKeyRef.current = null;
      }
      setActionError(msg);
      setActiveBottomTab("output");
    } finally {
      setSubmitting(false);
    }
  };

  if (loading) {
    return (
      <AppShell>
        <div className="flex items-center justify-center min-h-[60vh] text-slate-500 dark:text-slate-400 animate-pulse">
          Loading coding workspace…
        </div>
      </AppShell>
    );
  }

  if (error || !question) {
    return (
      <AppShell>
        <div className="max-w-xl mx-auto mt-10 bg-white dark:bg-[#13141a] border border-rose-200 dark:border-rose-900/40 rounded-2xl p-6 text-center space-y-4">
          <p className="text-rose-700 dark:text-rose-300 font-semibold">{error || "Problem not found"}</p>
          <Link href="/coding" className="inline-block text-sm text-indigo-600 dark:text-indigo-400 font-semibold hover:underline">
            ← Back to Coding Problems
          </Link>
        </div>
      </AppShell>
    );
  }

  return (
    <AppShell fullBleed>
      <div className="flex flex-col h-[calc(100vh-3.5rem)] overflow-hidden">
        {/* Workspace Action Bar */}
        <div className="bg-white dark:bg-[#111520] border-b border-slate-200 dark:border-slate-800 px-4 sm:px-6 py-2.5 flex flex-wrap items-center justify-between gap-3 flex-shrink-0">
          <div className="flex items-center gap-3">
            <Link href="/coding" className="text-xs font-semibold text-slate-500 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white">
              ← Problems
            </Link>
            <span className="text-slate-300 dark:text-slate-700">|</span>
            <h1 className="text-sm sm:text-base font-bold text-slate-900 dark:text-white">{question.title}</h1>
            <span className={`text-xs font-bold px-2.5 py-0.5 rounded-full border capitalize ${DIFF_BADGE[question.difficulty] || "bg-slate-100 text-slate-700"}`}>
              {question.difficulty}
            </span>
          </div>

          <div className="flex items-center gap-2 flex-wrap">
            <select
              value={language}
              onChange={(e) => {
                pendingIdempotencyKeyRef.current = null;
                setLanguage(e.target.value);
              }}
              className="px-3 py-1.5 text-xs font-semibold rounded-xl border border-slate-200 dark:border-white/10 bg-slate-50 dark:bg-[#1a1b22] text-slate-800 dark:text-slate-200 focus:outline-none focus:ring-2 focus:ring-indigo-500"
              aria-label="Select programming language"
            >
              {availableLangs.map((l) => (
                <option key={l} value={l}>{LANGUAGE_LABELS[l] || l}</option>
              ))}
            </select>

            <button
              onClick={handleResetCode}
              disabled={running || submitting}
              className="px-3 py-1.5 text-xs font-semibold rounded-xl border border-slate-200 dark:border-white/10 bg-white dark:bg-white/5 text-slate-700 dark:text-slate-300 hover:bg-slate-50 dark:hover:bg-white/10 disabled:opacity-50"
            >
              Reset
            </button>

            <button
              onClick={handleRun}
              disabled={running || submitting}
              className="px-4 py-1.5 text-xs font-bold rounded-xl bg-slate-800 dark:bg-white/15 text-white hover:bg-slate-700 dark:hover:bg-white/25 disabled:opacity-50"
            >
              {running ? "Running…" : "▶ Run Sample"}
            </button>

            <button
              onClick={handleSubmit}
              disabled={running || submitting}
              className="px-4 py-1.5 text-xs font-bold rounded-xl bg-emerald-600 text-white hover:bg-emerald-700 disabled:opacity-50 shadow-sm"
            >
              {submitting ? "Submitting…" : "Submit"}
            </button>
          </div>
        </div>

        {/* Split Pane */}
        <div className="flex-1 grid grid-cols-1 lg:grid-cols-12 gap-3 p-3 overflow-hidden">
          {/* LEFT: Problem Description / Submissions */}
          <section className="lg:col-span-5 bg-white dark:bg-[#13141a] rounded-2xl border border-slate-200 dark:border-white/5 flex flex-col overflow-hidden">
            <div className="border-b border-slate-200 dark:border-white/10 px-4 flex gap-5 flex-shrink-0">
              <button
                onClick={() => setActiveLeftTab("description")}
                className={`py-3 text-xs font-bold uppercase tracking-wide border-b-2 transition-colors ${
                  activeLeftTab === "description"
                    ? "border-indigo-600 text-indigo-600 dark:text-indigo-400"
                    : "border-transparent text-slate-500 dark:text-slate-400 hover:text-slate-800 dark:hover:text-slate-200"
                }`}
              >
                Description
              </button>
              <button
                onClick={() => setActiveLeftTab("submissions")}
                className={`py-3 text-xs font-bold uppercase tracking-wide border-b-2 transition-colors ${
                  activeLeftTab === "submissions"
                    ? "border-indigo-600 text-indigo-600 dark:text-indigo-400"
                    : "border-transparent text-slate-500 dark:text-slate-400 hover:text-slate-800 dark:hover:text-slate-200"
                }`}
              >
                Submissions ({recentHistory.length})
              </button>
            </div>

            <div className="p-5 overflow-y-auto space-y-5 text-sm leading-relaxed">
              {activeLeftTab === "description" ? (
                <>
                  <div className="flex flex-wrap gap-2">
                    {question.skills.map((s) => (
                      <span key={s.id} className="text-xs px-2.5 py-1 rounded-lg bg-indigo-50 dark:bg-indigo-900/30 text-indigo-700 dark:text-indigo-300 font-semibold">
                        {s.name}
                      </span>
                    ))}
                    <span className="text-xs px-2.5 py-1 rounded-lg bg-slate-100 dark:bg-white/10 text-slate-600 dark:text-slate-400">
                      ⏱ {question.time_limit_seconds}s · 💾 {question.memory_limit_mb}MB
                    </span>
                  </div>

                  <div className="text-slate-800 dark:text-slate-200 whitespace-pre-line">{question.description}</div>

                  {question.input_format && (
                    <div>
                      <h3 className="font-bold text-slate-900 dark:text-white mb-1">Input Format</h3>
                      <p className="text-slate-600 dark:text-slate-300 whitespace-pre-line">{question.input_format}</p>
                    </div>
                  )}

                  {question.output_format && (
                    <div>
                      <h3 className="font-bold text-slate-900 dark:text-white mb-1">Output Format</h3>
                      <p className="text-slate-600 dark:text-slate-300 whitespace-pre-line">{question.output_format}</p>
                    </div>
                  )}

                  {question.constraints && (
                    <div>
                      <h3 className="font-bold text-slate-900 dark:text-white mb-1">Constraints</h3>
                      <pre className="bg-slate-50 dark:bg-white/5 border border-slate-200 dark:border-white/10 rounded-xl p-3 text-xs font-mono text-slate-800 dark:text-slate-200 whitespace-pre-wrap">
                        {question.constraints}
                      </pre>
                    </div>
                  )}

                  <div className="space-y-3">
                    <h3 className="font-bold text-slate-900 dark:text-white">Examples</h3>
                    {question.sample_test_cases.map((tc, idx) => (
                      <div key={idx} className="bg-slate-50 dark:bg-white/5 border border-slate-200 dark:border-white/10 rounded-xl p-3.5 space-y-2">
                        <p className="text-xs font-bold text-slate-500 dark:text-slate-400 uppercase">Example {idx + 1}</p>
                        <div>
                          <span className="text-xs font-semibold text-slate-600 dark:text-slate-400">Input:</span>
                          <pre className="mt-1 bg-white dark:bg-[#090b10] border border-slate-200 dark:border-white/10 rounded-lg p-2 text-xs font-mono overflow-x-auto text-slate-800 dark:text-slate-200">
                            {tc.input}
                          </pre>
                        </div>
                        <div>
                          <span className="text-xs font-semibold text-slate-600 dark:text-slate-400">Expected Output:</span>
                          <pre className="mt-1 bg-white dark:bg-[#090b10] border border-slate-200 dark:border-white/10 rounded-lg p-2 text-xs font-mono overflow-x-auto text-slate-800 dark:text-slate-200">
                            {tc.expected_output}
                          </pre>
                        </div>
                        {tc.explanation && (
                          <p className="text-xs text-slate-600 dark:text-slate-400">
                            <span className="font-semibold">Explanation:</span> {tc.explanation}
                          </p>
                        )}
                      </div>
                    ))}
                  </div>
                </>
              ) : recentHistory.length === 0 ? (
                <p className="text-slate-500 dark:text-slate-400 text-center py-8">No submissions yet for this problem.</p>
              ) : (
                <div className="space-y-2.5">
                  {recentHistory.map((item) => (
                    <Link
                      key={item.id}
                      href={`/coding/history?submissionId=${item.id}`}
                      className="block p-3.5 rounded-xl border border-slate-200 dark:border-white/10 hover:border-indigo-400 bg-slate-50 dark:bg-white/5 transition-colors"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className={`text-xs font-bold px-2.5 py-0.5 rounded-full border ${STATUS_BADGE[item.status] || "bg-slate-100 text-slate-700"}`}>
                          {item.status}
                        </span>
                        <span className="text-xs text-slate-500 dark:text-slate-400">
                          {new Date(item.submitted_at).toLocaleString()}
                        </span>
                      </div>
                      <div className="mt-2 flex items-center gap-4 text-xs text-slate-600 dark:text-slate-400">
                        <span>{LANGUAGE_LABELS[item.language] || item.language}</span>
                        <span>Tests: {item.passed_tests}/{item.total_tests}</span>
                        {item.execution_time_ms !== null && <span>{item.execution_time_ms} ms</span>}
                      </div>
                    </Link>
                  ))}
                </div>
              )}
            </div>
          </section>

          {/* RIGHT: Monaco Editor + Output Console */}
          <section className="lg:col-span-7 flex flex-col gap-3 overflow-hidden">
            <div className="bg-[#1e1e1e] rounded-2xl border border-slate-200 dark:border-white/10 overflow-hidden flex-1 min-h-[280px]">
              <Editor
                height="100%"
                language={MONACO_LANGUAGE_MAP[language] || "python"}
                value={currentCode}
                onChange={handleCodeChange}
                theme="vs-dark"
                options={{
                  minimap: { enabled: false },
                  fontSize: 14,
                  scrollBeyondLastLine: false,
                  automaticLayout: true,
                  tabSize: 4,
                }}
              />
            </div>

            <div className="bg-white dark:bg-[#13141a] rounded-2xl border border-slate-200 dark:border-white/5 flex flex-col h-[250px] overflow-hidden flex-shrink-0">
              <div className="border-b border-slate-200 dark:border-white/10 px-4 flex items-center justify-between">
                <div className="flex gap-4">
                  {(["samples", "output", "submission"] as const).map((tab) => (
                    <button
                      key={tab}
                      onClick={() => setActiveBottomTab(tab)}
                      className={`py-2.5 text-xs font-bold uppercase tracking-wide border-b-2 transition-colors ${
                        activeBottomTab === tab
                          ? "border-indigo-600 text-indigo-600 dark:text-indigo-400"
                          : "border-transparent text-slate-500 dark:text-slate-400"
                      }`}
                    >
                      {tab === "samples" ? "Sample Results" : tab === "output" ? "Console Output" : "Submission"}
                    </button>
                  ))}
                </div>

                {(runResult || submitResult) && (
                  <span className="text-xs text-slate-500 dark:text-slate-400">
                    {activeBottomTab === "submission" && submitResult
                      ? `Runtime: ${submitResult.execution_time_ms ?? 0} ms`
                      : runResult
                      ? `Runtime: ${runResult.execution_time_ms ?? 0} ms`
                      : ""}
                  </span>
                )}
              </div>

              <div className="p-4 overflow-y-auto flex-1 text-sm">
                {actionError && (
                  <div className="mb-3 p-3 rounded-xl bg-rose-50 dark:bg-rose-900/20 border border-rose-200 dark:border-rose-900/40 text-rose-700 dark:text-rose-300 text-xs font-medium">
                    {actionError}
                  </div>
                )}

                {activeBottomTab === "samples" && (
                  !runResult ? (
                    <p className="text-slate-500 dark:text-slate-400 text-xs">
                      Click <strong>Run Sample</strong> to execute your code against visible sample test cases.
                    </p>
                  ) : (
                    <div className="space-y-3">
                      <div className="flex items-center gap-3">
                        <span className={`text-xs font-bold px-2.5 py-0.5 rounded-full border ${STATUS_BADGE[runResult.status] || "bg-slate-100 text-slate-700"}`}>
                          {runResult.status}
                        </span>
                        <span className="text-xs font-semibold text-slate-700 dark:text-slate-300">
                          {runResult.passed_tests} / {runResult.total_tests} sample tests passed
                        </span>
                      </div>
                      {runResult.sample_results.map((sr) => (
                        <div
                          key={sr.case_index}
                          className={`p-3 rounded-xl border text-xs space-y-1.5 ${
                            sr.passed
                              ? "bg-emerald-50/50 dark:bg-emerald-950/20 border-emerald-200 dark:border-emerald-900/40"
                              : "bg-rose-50/50 dark:bg-rose-950/20 border-rose-200 dark:border-rose-900/40"
                          }`}
                        >
                          <div className="flex items-center justify-between font-semibold text-slate-800 dark:text-slate-200">
                            <span>Sample #{sr.case_index + 1} — {sr.passed ? "PASSED" : sr.status}</span>
                            <span className="text-slate-500">{sr.execution_time_ms} ms</span>
                          </div>
                          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 font-mono">
                            <div>
                              <span className="text-slate-500 block">Input:</span>
                              <pre className="bg-white dark:bg-[#090b10] p-1.5 rounded border border-slate-200 dark:border-white/10 overflow-x-auto text-slate-800 dark:text-slate-200">{sr.input}</pre>
                            </div>
                            <div>
                              <span className="text-slate-500 block">Expected:</span>
                              <pre className="bg-white dark:bg-[#090b10] p-1.5 rounded border border-slate-200 dark:border-white/10 overflow-x-auto text-slate-800 dark:text-slate-200">{sr.expected_output}</pre>
                            </div>
                            <div>
                              <span className="text-slate-500 block">Actual:</span>
                              <pre className="bg-white dark:bg-[#090b10] p-1.5 rounded border border-slate-200 dark:border-white/10 overflow-x-auto text-slate-800 dark:text-slate-200">{sr.actual_output || "(empty)"}</pre>
                            </div>
                          </div>
                        </div>
                      ))}
                    </div>
                  )
                )}

                {activeBottomTab === "output" && (
                  <div className="space-y-3 text-xs font-mono">
                    {(runResult?.compile_output || submitResult?.compile_output) && (
                      <div>
                        <span className="font-bold text-amber-600 dark:text-amber-400 block mb-1">Compilation Output:</span>
                        <pre className="bg-slate-900 text-amber-200 p-3 rounded-xl overflow-x-auto whitespace-pre-wrap">
                          {submitResult?.compile_output || runResult?.compile_output}
                        </pre>
                      </div>
                    )}
                    {(runResult?.runtime_output || submitResult?.runtime_output) && (
                      <div>
                        <span className="font-bold text-rose-600 dark:text-rose-400 block mb-1">Runtime Error / Stderr:</span>
                        <pre className="bg-slate-900 text-rose-200 p-3 rounded-xl overflow-x-auto whitespace-pre-wrap">
                          {submitResult?.runtime_output || runResult?.runtime_output}
                        </pre>
                      </div>
                    )}
                    {!runResult?.compile_output && !submitResult?.compile_output && !runResult?.runtime_output && !submitResult?.runtime_output && !actionError && (
                      <p className="text-slate-500 dark:text-slate-400 font-sans">No compilation or runtime errors reported.</p>
                    )}
                  </div>
                )}

                {activeBottomTab === "submission" && (
                  !submitResult ? (
                    <p className="text-slate-500 dark:text-slate-400 text-xs">
                      Click <strong>Submit</strong> to evaluate your solution against all hidden and sample test cases.
                    </p>
                  ) : (
                    <div className="space-y-3">
                      <div className="flex flex-wrap items-center gap-3">
                        <span className={`text-sm font-bold px-3 py-1 rounded-full border ${STATUS_BADGE[submitResult.status] || "bg-slate-100 text-slate-700"}`}>
                          {submitResult.status}
                        </span>
                        <span className="text-sm font-semibold text-slate-800 dark:text-slate-200">
                          {submitResult.passed_tests} / {submitResult.total_tests} test cases passed
                        </span>
                        {submitResult.execution_time_ms !== null && (
                          <span className="text-xs text-slate-500 dark:text-slate-400">Max test duration: {submitResult.execution_time_ms} ms</span>
                        )}
                      </div>
                      <div className="p-3 rounded-xl bg-slate-50 dark:bg-white/5 border border-slate-200 dark:border-white/10 text-xs text-slate-700 dark:text-slate-300 space-y-1">
                        <p><strong>Submission ID:</strong> #{submitResult.id}</p>
                        <p>
                          <strong>Skill Twin Evidence:</strong>{" "}
                          {submitResult.skill_twin_eligible
                            ? "Processed as Bayesian skill evidence."
                            : "Not counted toward Skill Twin (compilation/infrastructure statuses do not penalize mastery)."}
                        </p>
                      </div>
                    </div>
                  )
                )}
              </div>
            </div>
          </section>
        </div>
      </div>
    </AppShell>
  );
}
