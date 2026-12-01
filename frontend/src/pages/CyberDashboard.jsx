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

import { useMemo, useState } from "react";
import Navbar from "../components/Navbar";
import { useAuth } from "../context/AuthContext";
import {
  Chip,
  CONFIDENCE_STYLES,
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
function CaseQueue({ cases, questions, selectedId, onSelect }) {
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
  const confStyle =
    CONFIDENCE_STYLES[(r.confidence || "").toLowerCase()] || CONFIDENCE_STYLES["n/a"];

  return (
    <div className="space-y-6">
      {/* Signals the analyst reads before anything else. */}
      <div className="flex flex-wrap items-center gap-2">
        {r.confidence && <Chip className={confStyle}>confidence: {r.confidence}</Chip>}
        {r.route_taken && (
          <Chip className="border-violet-400/30 bg-violet-400/10 text-violet-300">
            route: {r.route_taken}
          </Chip>
        )}
        <Chip className="border-cyan-400/30 bg-cyan-400/10 text-cyan-300">
          {r.retrieved_context_count ?? 0} similar case
          {r.retrieved_context_count === 1 ? "" : "s"} matched
        </Chip>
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

        {/* Model-generated and uncited, unlike the steps below — a small model
            will occasionally attach a real-sounding but wrong section number. */}
        {r.legal_category && (
          <div>
            <SectionLabel>Legal / regulatory category</SectionLabel>
            <p className="rounded-lg border border-white/10 bg-white/5 px-3 py-2 text-sm text-slate-200">
              {r.legal_category}
            </p>
            <div className="mt-1.5 flex flex-wrap items-center gap-2 text-[11px]">
              <span
                className={`rounded border px-1.5 py-0.5 font-medium ${ORIGIN_BADGES.analyst.style}`}
              >
                {ORIGIN_BADGES.analyst.label}
              </span>
              <span className="text-slate-500">
                Provisional — verify the section before citing it.
              </span>
            </div>
          </div>
        )}
      </div>

      {r.reasoning && (
        <div>
          <SectionLabel>Analyst reasoning</SectionLabel>
          <p className="rounded-lg border border-white/10 bg-black/20 px-3 py-2.5 text-sm leading-relaxed text-slate-300">
            {r.reasoning}
          </p>
        </div>
      )}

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
            title="SOC investigation playbook"
            subtitle="Indian statutory and procedural obligations first; MITRE ATT&CK mitigations appended as TTP context."
            steps={soc}
            accent="violet"
          />
        </div>
      )}

      {/* The sanitised, post-OCR text the pipeline actually reasoned over —
          the clearest evidence of what the screenshot contributed. */}
      {r.query && (
        <div>
          <SectionLabel>Analysed incident · post-OCR</SectionLabel>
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
