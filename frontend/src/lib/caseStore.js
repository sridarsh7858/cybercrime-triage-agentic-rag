/**
 * Shared case + Q&A store, backed by localStorage.
 *
 * This is the bridge between the two dashboards. The victim dashboard writes
 * cases and questions; the cybercrime dashboard reads them and writes answers
 * back. Because the medium is localStorage the handoff survives a reload and
 * propagates between tabs on the same browser — a question raised in one tab
 * appears in a cyber-cell tab already open beside it.
 *
 * It is deliberately not a network queue. Everything here lives in the
 * reporter's own browser, so treat it as a demo transport, not a case
 * management system.
 *
 * Shape
 * -----
 * case     { id, createdAt, filedBy, incident, result }
 *            `result` is the untouched AnalysisResponse from the backend, so
 *            the cyber dashboard can render fields the victim view never shows.
 * question { id, caseId, stepRef, stepText, track, text, askedBy, askedAt,
 *            answer, answeredBy, answeredAt }
 *            `stepRef`/`stepText` anchor the question to the mitigation step it
 *            was raised against; both are null for a general case question.
 */

import { useSyncExternalStore } from "react";

const CASES_KEY = "cct_cases";
const QUESTIONS_KEY = "cct_questions";

// Old cases are the first thing to go if we ever approach the storage quota.
// Fifty is far more than a demo needs and still nowhere near the 5MB ceiling.
const MAX_CASES = 50;

function newId() {
  if (typeof crypto !== "undefined" && crypto.randomUUID) return crypto.randomUUID();
  return `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`;
}

function readKey(key) {
  try {
    const raw = localStorage.getItem(key);
    const parsed = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    // Corrupt or unavailable storage (private mode, disabled cookies) must not
    // take the dashboard down with it — an empty store is a valid state.
    return [];
  }
}

function writeKey(key, value) {
  try {
    localStorage.setItem(key, JSON.stringify(value));
    return true;
  } catch {
    return false;
  }
}

// ---------------------------------------------------------------------------
// External store plumbing for useSyncExternalStore.
//
// The snapshot has to be reference-stable between changes: returning a freshly
// parsed object on every call would re-render forever. So we parse once, cache,
// and only re-parse when something actually writes.
// ---------------------------------------------------------------------------
let snapshot = { cases: readKey(CASES_KEY), questions: readKey(QUESTIONS_KEY) };
const listeners = new Set();

function emit() {
  snapshot = { cases: readKey(CASES_KEY), questions: readKey(QUESTIONS_KEY) };
  listeners.forEach((fn) => fn());
}

function subscribe(fn) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

// `storage` only fires in the *other* tabs, which is exactly the cross-dashboard
// case: victim asks in tab A, the cyber inbox in tab B updates without a reload.
if (typeof window !== "undefined") {
  window.addEventListener("storage", (e) => {
    if (e.key === CASES_KEY || e.key === QUESTIONS_KEY) emit();
  });
}

/** Subscribe a component to `{ cases, questions }`. */
export function useCaseStore() {
  return useSyncExternalStore(subscribe, () => snapshot, () => snapshot);
}

// ---------------------------------------------------------------------------
// Writes
// ---------------------------------------------------------------------------

/** Persist a completed triage run. Returns the new case id. */
export function saveCase({ incident, result, filedBy }) {
  const record = {
    id: newId(),
    createdAt: new Date().toISOString(),
    filedBy: filedBy || "anonymous",
    incident: incident || result?.query || "",
    result: result || {},
  };
  const next = [record, ...readKey(CASES_KEY)].slice(0, MAX_CASES);
  writeKey(CASES_KEY, next);
  emit();
  return record.id;
}

/**
 * Raise a question against a case, optionally anchored to one mitigation step.
 * This is the handoff: the moment it lands the cybercrime dashboard sees it.
 */
export function askQuestion({ caseId, step, track = "consumer", text, askedBy }) {
  const body = (text || "").trim();
  if (!caseId || !body) return null;

  const record = {
    id: newId(),
    caseId,
    stepRef: step?.reference_id || null,
    stepText: step?.text || null,
    track,
    text: body,
    askedBy: askedBy || "anonymous",
    askedAt: new Date().toISOString(),
    answer: null,
    answeredBy: null,
    answeredAt: null,
  };
  writeKey(QUESTIONS_KEY, [...readKey(QUESTIONS_KEY), record]);
  emit();
  return record.id;
}

/** Answer a pending question from the cyber-cell side. */
export function answerQuestion(questionId, { text, answeredBy }) {
  const body = (text || "").trim();
  if (!questionId || !body) return false;

  const next = readKey(QUESTIONS_KEY).map((q) =>
    q.id === questionId
      ? {
          ...q,
          answer: body,
          answeredBy: answeredBy || "cyber cell",
          answeredAt: new Date().toISOString(),
        }
      : q
  );
  writeKey(QUESTIONS_KEY, next);
  emit();
  return true;
}

/** Drop a case and every question raised against it. */
export function deleteCase(caseId) {
  writeKey(CASES_KEY, readKey(CASES_KEY).filter((c) => c.id !== caseId));
  writeKey(QUESTIONS_KEY, readKey(QUESTIONS_KEY).filter((q) => q.caseId !== caseId));
  emit();
}

/** Wipe both stores. Used by the "clear demo data" control. */
export function clearAll() {
  writeKey(CASES_KEY, []);
  writeKey(QUESTIONS_KEY, []);
  emit();
}

// ---------------------------------------------------------------------------
// Selectors — plain functions over a snapshot, so components stay declarative.
// ---------------------------------------------------------------------------

export const questionsForCase = (questions, caseId) =>
  questions.filter((q) => q.caseId === caseId);

/** Questions raised against one specific step of one case. */
export const questionsForStep = (questions, caseId, step) =>
  questions.filter(
    (q) =>
      q.caseId === caseId &&
      q.stepRef != null &&
      step?.reference_id != null &&
      q.stepRef === step.reference_id
  );

/** Case-level questions that were not tied to any single step. */
export const generalQuestions = (questions, caseId) =>
  questions.filter((q) => q.caseId === caseId && q.stepRef == null);

export const isPending = (q) => !q.answer;

export const pendingCount = (questions, caseId) =>
  questions.filter((q) => isPending(q) && (caseId == null || q.caseId === caseId)).length;

/** "12 Aug, 14:32" — short enough for a list row. */
export function formatWhen(iso) {
  if (!iso) return "";
  try {
    return new Date(iso).toLocaleString(undefined, {
      day: "numeric",
      month: "short",
      hour: "2-digit",
      minute: "2-digit",
    });
  } catch {
    return iso;
  }
}
