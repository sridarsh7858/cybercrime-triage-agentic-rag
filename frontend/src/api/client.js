import { API_BASE_URL } from "../lib/config";

/**
 * Phase 2 backend client.
 *
 *   POST /api/v1/analyze             text and/or screenshot -> LangGraph result
 *   POST /api/v1/scam/convert        scam check follow-up -> report_only | draft
 *   GET  /api/v1/cases               server case store (complaints + scam reports)
 *   GET  /api/v1/cases/{id}/linked   linked cases for the cyber cell
 *
 * Every step the UI shows comes from a cited playbook step: { text, authority,
 * source, url, reference_id, phase, ... }. Never flatten them to strings.
 */

async function request(path, init) {
  let res;
  try {
    res = await fetch(`${API_BASE_URL}${path}`, init);
  } catch {
    throw new Error(
      `Could not reach the backend at ${API_BASE_URL}. Is the FastAPI server running?`
    );
  }
  let data = null;
  try {
    data = await res.json();
  } catch {
    // Non-JSON error body (e.g. proxy/HTML error page)
  }
  if (!res.ok) {
    const detail =
      (data && (data.detail || data.message)) || `Request failed with status ${res.status}`;
    throw new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
  }
  return data;
}

/**
 * Submit a message (and/or screenshot) to the pipeline.
 * intent="complaint" files a draft the user confirmed after a scam check
 * (skips the router); origin records where the complaint came from.
 */
export async function analyzeIncident({ query, file, intent, origin }) {
  const form = new FormData();
  if (query && query.trim()) form.append("query", query.trim());
  if (file) form.append("file", file);
  if (intent) form.append("intent", intent);
  if (origin) form.append("origin", origin);
  const data = await request("/api/v1/analyze", { method: "POST", body: form });
  return adaptPhase2(data);
}

/** After a scam check: the follow-up answers -> { action: "report_only" | "draft", ... }. */
export async function convertScam({ message, answers }) {
  const d = await request("/api/v1/scam/convert", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message, answers }),
  });
  return { ...d, steps: (d.steps || []).map(adaptStep) };
}

/** Cases linked to a stored case (shared identifiers / similar text). */
export function fetchLinked(caseId) {
  return request(`/api/v1/cases/${caseId}/linked`);
}

/** Server-side case store; kind = "complaint" | "scam_report" | undefined (all). */
export function fetchCases(kind) {
  return request(`/api/v1/cases${kind ? `?kind=${kind}` : ""}`);
}

/** "financial_fraud/upi" -> "Financial fraud · UPI" */
export function prettyLabel(label) {
  if (!label) return null;
  const words = { upi: "UPI", sim: "SIM", bec: "BEC (business email)", csam: "CSAM",
    ewallet: "E-wallet", demat: "Demat / trading", vishing: "Fraud call (vishing)" };
  const nice = (part) =>
    part.split("_").map((w, i) => words[w] || (i === 0 ? w[0].toUpperCase() + w.slice(1) : w)).join(" ");
  const [cat, sub] = label.split("/");
  return sub && sub !== "general" ? `${nice(cat)} · ${nice(sub)}` : nice(cat);
}

const PHASE_NAMES = { immediate: "Right now", within_24h: "Within 24 hours", follow_up: "Follow-up" };

/** A Phase 2 playbook step -> the step object the UI renders. Every one is cited. */
export function adaptStep(s) {
  return {
    text: s.text,
    origin: "playbook",
    authority: s.authority,
    source: `${s.source_title} - ${s.cite}`,
    cite: s.cite,
    url: s.url,
    reference_id: s.id,
    phase: s.phase,
    phaseName: PHASE_NAMES[s.phase] || s.phase,
    conditional: s.conditional,
    condition: s.condition,
  };
}

/**
 * Phase 2 API (LangGraph state) -> the fields the dashboards read.
 * The raw response is kept under `p2` for the Phase 2 panels
 * (priority, officer note, fact form, linked/similar cases, timings).
 */
export function adaptPhase2(d) {
  if (!d || d.threat_classification !== undefined) return d; // already adapted / Phase 1
  const c = d.classification || {};
  const plan = d.plan || {};
  const facts = d.facts?.text || {};
  return {
    query: d.clean_text || d.text || "",
    intent: d.intent,
    route_taken: d.intent ? `${d.intent} (${d.route?.source || "?"})` : null,
    threat_classification: prettyLabel(c.label),
    label: c.label || null,
    confidence: c.confidence != null ? `${Math.round(c.confidence * 100)}%` : null,
    low_confidence: !!c.low_confidence,
    top3: c.top3 || [],
    reasoning: null,
    retrieved_context_count: (d.hits || []).length,
    case_id: d.case_id || null,
    linked_cases: d.linked_cases || [],
    consumer_mitigation_steps: (plan.citizen || []).map(adaptStep),
    soc_investigation_playbook: (plan.cyber_cell || []).map(adaptStep),
    help_steps: (d.help?.steps || []).map(adaptStep),
    help_answer: d.help?.answer || null,
    scam: d.scam ? { ...d.scam, steps: (d.scam.steps || []).map(adaptStep) } : null,
    reply: d.reply || null,
    incident_tags: d.understanding
      ? [...(d.understanding.tactics || []), ...(d.understanding.how_contacted ? [d.understanding.how_contacted] : [])]
      : [...(facts.methods || []), ...(facts.contact_channel ? [facts.contact_channel] : [])],
    triage_citizen: d.triage?.citizen || null,
    triage_officer: d.triage?.cyber_cell || null,
    understanding: d.understanding || null,
    p2: d,
  };
}
