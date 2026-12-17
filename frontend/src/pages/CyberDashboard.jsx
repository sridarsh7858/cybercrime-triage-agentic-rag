/**
 * Cybercrime-cell dashboard — the full outlook on every filed case.
 *
 * This is the counterpart to the victim view. Where that one shows seven
 * actions, this one shows everything the pipeline produced and everything the
 * complainant has since asked: classification, provisional legal category,
 * retrieval and routing internals, the post-OCR text the model actually read,
 * the consumer track (so the cell knows what the victim was told), the SOC
 * investigation playbook with its ATT&CK tail, and the question queue.
 *
 * Answers written here go back into the shared store and surface in the
 * victim's own thread on the step they asked about.
 */

import { useEffect, useMemo, useState } from "react";
import TriageAnswer from "../components/TriageAnswer";
import Navbar from "../components/Navbar";
import { fetchCases, fetchLinked, prettyLabel } from "../api/client";
import { useAuth } from "../context/AuthContext";
import {
  Chip,
  EmptyPanel,
  ORIGIN_BADGES,
  SectionLabel,
  StepList,
} from "../components/ReportPrimitives";
import { QuestionCard } from "../components/QuestionThread";
import {
  answerQuestion,
  clearAll,
  deleteCase,
  formatWhen,
  isPending,
  pendingCount,
  questionsForCase,
  questionsForStep,
  useCaseStore,
} from "../lib/caseStore";

export default function CyberDashboard() {
  const { user } = useAuth();
  const { cases, questions } = useCaseStore();
  const [selectedId, setSelectedId] = useState(null);
  const [tab, setTab] = useState("outlook"); // "outlook" | "queries"

  const selected = useMemo(
    () => cases.find((c) => c.id === selectedId) || cases[0] || null,
    [cases, selectedId]
  );

  const openTotal = pendingCount(questions);

  const reply = (questionId, text) =>
    answerQuestion(questionId, { text, answeredBy: user?.username || "cyber cell" });

  return (
    <div className="cyber-bg min-h-screen">
      <Navbar />

      <main className="mx-auto max-w-7xl px-5 py-8">
        <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
          <div>
            <h2 className="text-xl font-semibold text-white">Cybercrime Cell Console</h2>
            <p className="mt-1 text-sm text-slate-400">
              Full investigative outlook on every filed case, plus the questions
              complainants have raised against the guidance they were given.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <Chip className="border-violet-400/30 bg-violet-400/10 text-violet-300">
              {cases.length} case{cases.length === 1 ? "" : "s"}
            </Chip>
            <Chip
              className={
                openTotal
                  ? "border-amber-400/30 bg-amber-400/10 text-amber-300"
                  : "border-emerald-400/30 bg-emerald-400/10 text-emerald-300"
              }
            >
              {openTotal} open quer{openTotal === 1 ? "y" : "ies"}
            </Chip>
          </div>
        </div>

        {cases.length === 0 ? (
          <div className="glass rounded-2xl p-10">
            <EmptyPanel
              icon="inbox"
              title="No cases have been filed yet."
              hint="Run a triage on the complainant dashboard and it will appear here."
            />
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-[20rem_minmax(0,1fr)]">
            <CaseQueue
              cases={cases}
              questions={questions}
              selectedId={selected?.id}
              onSelect={(id) => {
                setSelectedId(id);
                setTab("outlook");
              }}
            />

            <section className="glass rounded-2xl p-5 sm:p-6">
              <div className="mb-4 flex flex-wrap items-center justify-between gap-3 border-b border-white/10 pb-3">
                <div className="flex gap-1">
                  <TabButton active={tab === "outlook"} onClick={() => setTab("outlook")}>
                    Full outlook
                  </TabButton>
                  <TabButton active={tab === "queries"} onClick={() => setTab("queries")}>
                    Complainant queries
                    {pendingCount(questions, selected?.id) > 0 && (
                      <span className="ml-1.5 rounded-full bg-amber-400/20 px-1.5 text-[10px] font-semibold text-amber-300">
                        {pendingCount(questions, selected.id)}
                      </span>
                    )}
                  </TabButton>
                </div>
                <button
                  type="button"
                  onClick={() => {
                    deleteCase(selected.id);
                    setSelectedId(null);
                  }}
                  className="rounded-md border border-white/10 px-2.5 py-1 text-xs text-slate-400 transition hover:border-rose-400/40 hover:text-rose-200"
                >
                  Close case
                </button>
              </div>

              {tab === "outlook" ? (
                <FullOutlook
                  record={selected}
                  questions={questionsForCase(questions, selected.id)}
                />
              ) : (
                <QueryQueue
                  record={selected}
                  questions={questionsForCase(questions, selected.id)}
                  onAnswer={reply}
                />
              )}
            </section>
          </div>
        )}

        <ScamReports />

        {cases.length > 0 && (
          <div className="mt-6 flex justify-end">
            <button
              type="button"
              onClick={clearAll}
              className="text-xs text-slate-600 transition hover:text-rose-300"
            >
              Clear all local demo data
            </button>
          </div>
        )}
      </main>
    </div>
  );
}

function TabButton({ active, onClick, children }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={`rounded-lg px-3 py-1.5 text-sm font-medium transition ${
        active
          ? "bg-violet-500/15 text-violet-200"
          : "text-slate-400 hover:bg-white/5 hover:text-slate-200"
      }`}
    >
      {children}
    </button>
  );
}

/** Left rail: every filed case, newest first, flagged when a query is waiting. */
const PRIORITY_STYLES = {
  5: "border-rose-400/40 bg-rose-500/15 text-rose-200",
  4: "border-orange-400/40 bg-orange-500/15 text-orange-200",
  3: "border-amber-400/30 bg-amber-400/10 text-amber-200",
  2: "border-slate-400/30 bg-slate-400/10 text-slate-300",
  1: "border-slate-400/30 bg-slate-400/10 text-slate-400",
};
const priorityOf = (c) => c.result?.p2?.summary?.priority ?? 0;

function PriorityBadge({ value }) {
  if (!value) return null;
  return (
    <span className={`shrink-0 rounded-md border px-1.5 py-0.5 text-[10px] font-bold ${PRIORITY_STYLES[value]}`}>
      P{value}
    </span>
  );
}

function CaseQueue({ cases, questions, selectedId, onSelect }) {
  // Highest priority first, newest first inside a priority.
  cases = [...cases].sort((a, b) => priorityOf(b) - priorityOf(a) ||
    (b.createdAt || "").localeCompare(a.createdAt || ""));
  return (
    <aside className="glass max-h-[calc(100vh-10rem)] overflow-y-auto rounded-2xl p-4 lg:sticky lg:top-24 lg:self-start">
      <SectionLabel className="mb-2.5">Case queue</SectionLabel>
      <ul className="space-y-2">
        {cases.map((c) => {
          const open = pendingCount(questions, c.id);
          const active = c.id === selectedId;
          return (
            <li key={c.id}>
              <button
                type="button"
                onClick={() => onSelect(c.id)}
                className={`w-full rounded-lg border px-3 py-2.5 text-left transition ${
                  active
                    ? "border-violet-400/40 bg-violet-400/10"
                    : "border-white/10 bg-white/[0.03] hover:border-white/20"
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <PriorityBadge value={priorityOf(c)} />
                  <p className="min-w-0 flex-1 truncate text-sm font-medium text-slate-200">
                    {c.result?.threat_classification || "Unclassified"}
                  </p>
                  {open > 0 && (
                    <span className="mt-0.5 shrink-0 rounded-full border border-amber-400/30 bg-amber-400/15 px-1.5 text-[10px] font-semibold text-amber-300">
                      {open}
                    </span>
                  )}
                </div>
                <p className="mt-0.5 line-clamp-2 text-xs leading-snug text-slate-500">
                  {c.incident}
                </p>
                <p className="mt-1.5 text-[11px] text-slate-600">
                  {c.filedBy} · {formatWhen(c.createdAt)}
                </p>
              </button>
            </li>
          );
        })}
      </ul>
    </aside>
  );
}

/** Everything the pipeline produced for one case. */
function FullOutlook({ record, questions }) {
  const r = record.result || {};
  const consumer = r.consumer_mitigation_steps || [];
  const soc = r.soc_investigation_playbook || [];

  return (
    <div className="space-y-6">
      {/* Signals the analyst reads before anything else. */}
      <div className="flex flex-wrap items-center gap-2">
        {r.confidence && (
          <Chip className={r.low_confidence
            ? "border-amber-400/30 bg-amber-400/10 text-amber-300"
            : "border-emerald-400/30 bg-emerald-400/10 text-emerald-300"}>
            TF-IDF confidence: {r.confidence}{r.low_confidence ? " · low, check the label" : ""}
          </Chip>
        )}
        {r.route_taken && (
          <Chip className="border-violet-400/30 bg-violet-400/10 text-violet-300">
            route: {r.route_taken}
          </Chip>
        )}
        {r.p2?.route?.source === "user" && (
          <Chip className="border-amber-400/30 bg-amber-400/10 text-amber-300">
            from scam check · draft confirmed by victim
          </Chip>
        )}
        {r.case_id && (
          <Chip className="border-white/10 bg-white/5 font-mono text-slate-400">case {r.case_id}</Chip>
        )}
        <Chip className="border-white/10 bg-white/5 text-slate-400">
          filed by {record.filedBy} · {formatWhen(record.createdAt)}
        </Chip>
      </div>

      <div className="grid grid-cols-1 gap-5 md:grid-cols-2">
        {r.threat_classification && (
          <div>
            <SectionLabel>Threat classification</SectionLabel>
            <div className="inline-flex items-center gap-2 rounded-lg border border-cyan-400/30 bg-cyan-400/10 px-3 py-2 text-sm font-semibold text-cyan-200">
              <span className="h-2 w-2 rounded-full bg-cyan-400 shadow-[0_0_8px_rgba(34,211,238,0.8)]" />
              {r.threat_classification}
            </div>
          </div>
        )}

        <Phase2Header p2={r.p2} />
      </div>

      <TriageAnswer triage={r.triage_officer} title="Officer brief (RAG, cited)" accent="violet" showDebug />

      <Phase2Panels p2={r.p2} />

      {r.top3?.length > 0 && (
        <div>
          <SectionLabel>Why this label (TF-IDF + Logistic Regression, top 3)</SectionLabel>
          <ul className="space-y-1.5">
            {r.top3.map((t) => (
              <li key={t.label} className="flex items-center gap-3 text-xs">
                <span className="w-64 shrink-0 truncate text-slate-300">{prettyLabel(t.label)}</span>
                <span className="h-2 flex-1 overflow-hidden rounded bg-white/5">
                  <span className="block h-full rounded bg-cyan-400/70" style={{ width: `${Math.round(t.prob * 100)}%` }} />
                </span>
                <span className="w-10 text-right font-mono text-slate-400">{Math.round(t.prob * 100)}%</span>
              </li>
            ))}
          </ul>
        </div>
      )}

      <LinkedCases caseId={r.case_id} initial={r.linked_cases} />

      {/* What the victim was told. The cell needs this verbatim: a complainant
          who says "I did step 3" means this step 3. */}
      {consumer.length > 0 && (
        <div className="rounded-xl border border-cyan-400/15 bg-cyan-400/[0.04] p-4">
          <StepList
            title="Consumer track — issued to the complainant"
            subtitle="Exactly what the victim sees on their dashboard."
            steps={consumer}
            accent="cyan"
            renderStepExtra={(step) => {
              const asked = questionsForStep(questions, record.id, step);
              if (!asked.length) return null;
              const open = asked.filter(isPending).length;
              return (
                <p className="mt-1.5 text-[11px] font-medium text-amber-300">
                  {asked.length} question{asked.length === 1 ? "" : "s"} raised on this
                  step{open > 0 ? ` · ${open} unanswered` : ""}
                </p>
              );
            }}
          />
        </div>
      )}

      {soc.length > 0 && (
        <div className="rounded-xl border border-violet-400/15 bg-violet-400/[0.04] p-4">
          <StepList
            title="Cyber-cell investigation playbook"
            subtitle="Every step cited to an official source (I4C, RBI, CERT-In, BSA/BNS, MITRE ATT&CK)."
            steps={soc}
            accent="violet"
          />
        </div>
      )}

      {/* The sanitised, post-OCR text the pipeline actually reasoned over —
          the clearest evidence of what the screenshot contributed. */}
      {r.query && (
        <div>
          <SectionLabel>Analysed text (after sanitising / OCR)</SectionLabel>
          <p className="rounded-lg border border-white/10 bg-black/20 px-3 py-2.5 text-sm leading-relaxed text-slate-400">
            {r.query}
          </p>
          {r.incident_tags?.length > 0 && (
            <div className="mt-2 flex flex-wrap gap-1.5">
              {r.incident_tags.map((tag) => (
                <span
                  key={tag}
                  className="rounded border border-white/10 bg-white/5 px-1.5 py-0.5 font-mono text-[11px] text-slate-400"
                >
                  {tag}
                </span>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

/** Inbound questions for one case: unanswered first, then the resolved ones. */
function QueryQueue({ record, questions, onAnswer }) {
  const open = questions.filter(isPending);
  const closed = questions.filter((q) => !isPending(q));

  if (!questions.length) {
    return (
      <EmptyPanel
        icon="inbox"
        title="The complainant has not asked anything yet."
        hint="Questions raised against a mitigation step land here."
      />
    );
  }

  return (
    <div className="space-y-6">
      <div>
        <SectionLabel>
          Awaiting response ({open.length})
        </SectionLabel>
        {open.length ? (
          <div className="space-y-3">
            {open.map((q) => (
              <QuestionCard key={q.id} question={q} onAnswer={onAnswer} />
            ))}
          </div>
        ) : (
          <p className="rounded-lg border border-emerald-400/20 bg-emerald-400/[0.06] px-3 py-2.5 text-sm text-emerald-200">
            Nothing pending on {record.result?.threat_classification || "this case"}.
          </p>
        )}
      </div>

      {closed.length > 0 && (
        <div>
          <SectionLabel>Answered ({closed.length})</SectionLabel>
          <div className="space-y-3">
            {closed.map((q) => (
              <QuestionCard key={q.id} question={q} />
            ))}
          </div>
        </div>
      )}
    </div>
  );
}


/** Priority + the rule reasons behind it, next to the label. */
function Phase2Header({ p2 }) {
  const sm = p2?.summary;
  if (!sm) return null;
  return (
    <div>
      <SectionLabel>Priority (rule-based, explainable)</SectionLabel>
      <div className="flex items-center gap-2">
        <span className={`rounded-lg border px-3 py-2 text-sm font-bold ${PRIORITY_STYLES[sm.priority]}`}>
          P{sm.priority} / 5
        </span>
        <ul className="text-[11px] leading-snug text-slate-400">
          {sm.priority_reasons.map((x) => <li key={x}>• {x}</li>)}
        </ul>
      </div>
    </div>
  );
}

const fmt = (v) => (Array.isArray(v) ? v.join(", ") : v === true ? "yes" : v === false ? "no" : v);

/** Officer note, fact form, identifiers, similar past cases, timings. */
function Phase2Panels({ p2 }) {
  if (!p2) return null;
  const note = p2.summary?.officer_note;
  const u = p2.understanding;
  const facts = u
    ? Object.fromEntries(Object.entries(u).filter(([k]) => !["summary", "search_query", "source", "error"].includes(k)))
    : p2.facts?.text || {};
  const ids = p2.facts?.identifiers || p2.identifiers || {};
  const idRows = Object.entries(ids).filter(([, v]) => v && v.length);
  const factRows = Object.entries(facts).filter(([, v]) => v !== null && v !== "" && v !== "unknown" && !(Array.isArray(v) && !v.length));
  const hits = p2.hits || [];
  return (
    <div className="space-y-5">
      {note && (
        <div className="rounded-xl border border-white/10 bg-black/20 p-4">
          <SectionLabel>Officer note {note.source === "llm" ? "(LLM, facts only - no advice)" : "(rules)"}</SectionLabel>
          <p className="text-sm leading-relaxed text-slate-200">{note.summary}</p>
          {note.missing_info?.length > 0 && (
            <>
              <p className="mt-3 text-[11px] font-semibold uppercase tracking-wider text-amber-300">Ask the victim</p>
              <ul className="mt-1 list-disc pl-5 text-sm text-slate-300">
                {note.missing_info.map((q) => <li key={q}>{q}</li>)}
              </ul>
            </>
          )}
        </div>
      )}
      {p2.summary?.headline && (
        <p className="text-xs text-slate-400"><span className="text-slate-500">Headline:</span> {p2.summary.headline}</p>
      )}

      <div className="grid grid-cols-1 gap-5 md:grid-cols-2">
        <div>
          <SectionLabel>{u ? "What the LLM understood (grounded)" : "Fact form (LLM + grounding rules)"}</SectionLabel>
          {factRows.length ? (
            <table className="w-full text-xs">
              <tbody>
                {factRows.map(([k, v]) => (
                  <tr key={k} className="border-b border-white/5">
                    <td className="py-1 pr-2 text-slate-500">{k.replaceAll("_", " ")}</td>
                    <td className="py-1 text-slate-200">{fmt(v)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : <p className="text-xs text-slate-500">No facts stated (unknown facts show as conditional steps).</p>}
        </div>
        <div>
          <SectionLabel>Identifiers (regex, exact)</SectionLabel>
          {idRows.length ? (
            <table className="w-full text-xs">
              <tbody>
                {idRows.map(([k, v]) => (
                  <tr key={k} className="border-b border-white/5">
                    <td className="py-1 pr-2 text-slate-500">{k.replaceAll("_", " ")}</td>
                    <td className="py-1 font-mono text-slate-200">{fmt(v)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : <p className="text-xs text-slate-500">None found in the text.</p>}
        </div>
      </div>

      {hits.length > 0 && (
        <div>
          <SectionLabel>Similar past cases from the dataset (shown because the label confidence is low; hybrid BM25 + vector) · their majority label: {p2.knn_label}</SectionLabel>
          <ul className="space-y-2">
            {hits.map((h) => (
              <li key={h.id} className="rounded-lg border border-white/10 bg-white/[0.03] px-3 py-2">
                <div className="flex flex-wrap items-center gap-2 text-[11px]">
                  <span className="rounded border border-cyan-400/30 bg-cyan-400/10 px-1.5 py-0.5 text-cyan-300">{h.label}</span>
                  <span className="font-mono text-slate-500">#{h.id}</span>
                  <span className="text-slate-500">BM25 rank {h.bm25_rank ?? "-"} · vector rank {h.vec_rank ?? "-"}
                    {h.rerank_score != null && ` · rerank ${h.rerank_score.toFixed(2)}`}</span>
                </div>
                <p className="mt-1 text-xs leading-snug text-slate-400">{h.snippet}</p>
              </li>
            ))}
          </ul>
        </div>
      )}

      {p2.timings && (
        <p className="font-mono text-[11px] text-slate-600">
          {Object.entries(p2.timings).map(([k, v]) => `${k} ${v}ms`).join(" · ")}
        </p>
      )}
    </div>
  );
}

/**
 * RAG #3: cases linked to this one in the LIVE case store (backend), by a
 * shared suspect identifier (phone, UPI ID, URL...) or a very similar text.
 * Re-fetched on open, so links to cases filed later also show up.
 */
function LinkedCases({ caseId, initial }) {
  const [links, setLinks] = useState(initial || []);
  const [error, setError] = useState("");
  useEffect(() => {
    setLinks(initial || []);
    setError("");
    if (!caseId) return;
    let alive = true;
    fetchLinked(caseId)
      .then((d) => alive && setLinks(d.linked_cases || []))
      .catch((e) => alive && setError(e.message));
    return () => { alive = false; };
  }, [caseId]); // eslint-disable-line react-hooks/exhaustive-deps

  if (!caseId) return null;
  return (
    <div>
      <SectionLabel>Linked cases (same identifier or same scam script)</SectionLabel>
      {error && <p className="text-xs text-rose-300">{error}</p>}
      {!error && links.length === 0 && (
        <p className="text-xs text-slate-500">No other complaint or scam report shares an identifier or text with this case yet.</p>
      )}
      <ul className="space-y-2">
        {links.map((l) => (
          <li key={l.id} className="rounded-lg border border-white/10 bg-white/[0.03] px-3 py-2">
            <div className="flex flex-wrap items-center gap-2 text-[11px]">
              <span className={`rounded border px-1.5 py-0.5 ${l.reason.startsWith("shared")
                ? "border-rose-400/30 bg-rose-500/10 text-rose-200"
                : "border-cyan-400/30 bg-cyan-400/10 text-cyan-300"}`}>{l.reason}</span>
              <span className="text-slate-400">{l.kind === "scam_report" ? "scam report" : prettyLabel(l.label) || "complaint"}</span>
              <span className="font-mono text-slate-500">#{l.id}</span>
              {l.text_similarity != null && <span className="text-slate-500">text similarity {l.text_similarity}</span>}
            </div>
            {l.shared?.length > 0 && (
              <p className="mt-1 font-mono text-[11px] text-rose-200">{l.shared.join(" · ")}</p>
            )}
            <p className="mt-1 text-xs leading-snug text-slate-400">{l.snippet}</p>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** Scam reports: messages users checked but did not engage with (no complaint). */
function ScamReports() {
  const [items, setItems] = useState(null);
  const [error, setError] = useState("");
  const load = () =>
    fetchCases("scam_report")
      .then((d) => { setItems(d.cases || []); setError(""); })
      .catch((e) => setError(e.message));
  useEffect(() => { load(); }, []);

  return (
    <section className="glass mt-6 rounded-2xl p-5">
      <div className="mb-2 flex items-center justify-between">
        <SectionLabel className="mb-0">Scam reports (checked by citizens, nothing lost)</SectionLabel>
        <button type="button" onClick={load} className="text-xs text-cyan-400 hover:text-cyan-300">Refresh</button>
      </div>
      {error && <p className="text-xs text-rose-300">{error}</p>}
      {items && items.length === 0 && <p className="text-xs text-slate-500">None yet.</p>}
      <ul className="space-y-2">
        {(items || []).slice(0, 20).map((c) => {
          const ids = Object.values(c.identifiers || {}).flat();
          return (
            <li key={c.id} className="rounded-lg border border-white/10 bg-white/[0.03] px-3 py-2">
              <div className="flex flex-wrap gap-2 text-[11px] text-slate-500">
                <span className="font-mono">#{c.id}</span>
                <span>{formatWhen(c.created_at)}</span>
                {ids.length > 0 && <span className="font-mono text-rose-200">{ids.join(" · ")}</span>}
              </div>
              <p className="mt-1 line-clamp-2 text-xs text-slate-300">{c.text}</p>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
