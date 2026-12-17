/**
 * Victim dashboard — what the person who was defrauded sees.
 *
 * Scope is deliberately narrow: the incident they file, the mitigation steps
 * they are supposed to act on, and a channel to ask about any step they do not
 * understand. The investigative material — SOC playbook, ATT&CK mitigations,
 * legal section, retrieval internals — is not shown here. That is the point of
 * splitting the dashboards: a complainant acting inside the golden hour should
 * be reading seven actions, not a case file.
 *
 * Questions raised here are written to the shared store and picked up by the
 * cybercrime dashboard. Answers come back into the same thread.
 */

import { useMemo, useRef, useState } from "react";
import Navbar from "../components/Navbar";
import { analyzeIncident } from "../api/client";
import { useAuth } from "../context/AuthContext";
import {
  Chip,
  EmptyPanel,
  SectionLabel,
  Spinner,
  StepList,
} from "../components/ReportPrimitives";
import { AskBox, QuestionCard } from "../components/QuestionThread";
import ScamCheck from "../components/ScamCheck";
import TriageAnswer from "../components/TriageAnswer";
import {
  askQuestion,
  formatWhen,
  generalQuestions,
  isPending,
  questionsForCase,
  questionsForStep,
  saveCase,
  useCaseStore,
} from "../lib/caseStore";

const SAMPLES = [
  "Yesterday a person called saying he is from SBI customer care and my KYC is pending. He sent a link on whatsapp, I opened it and entered my card details and OTP. Then Rs 45000 was debited from my account. His number is 9876543210.",
  "mujhe ek call aaya bola aapka parcel me drugs mila hai CBI officer hu video call pe digital arrest bola aur Rs 2 lakh transfer karwa liye",
  "Someone made a fake instagram profile with my photos and is sending messages to my friends asking for money",
  "I got an SMS saying my electricity connection will be cut tonight, call this number. Is this a scam?",
  "Got this on WhatsApp: 'Part time job, earn Rs 3000 per day by liking YouTube videos, join our Telegram https://t.me/xyz'. Is this a scam?",
  "how do I block my debit card",
];

/** Small talk / help question: answered on the spot, not filed as a case. */
function InlineAnswer({ data }) {
  if (data.reply) {
    return (
      <p className="rounded-lg border border-cyan-400/20 bg-cyan-400/[0.06] px-4 py-3 text-sm leading-relaxed text-slate-200">
        {data.reply}
      </p>
    );
  }
  return (
    <div className="space-y-3">
      <Chip className="border-cyan-400/30 bg-cyan-400/10 text-cyan-300">general question · not filed as a case</Chip>
      {data.help_steps?.length ? (
        <StepList title={data.help_answer || "From the official guidance"} steps={data.help_steps} accent="cyan" />
      ) : (
        <p className="text-sm text-slate-300">{data.help_answer}</p>
      )}
    </div>
  );
}

export default function VictimDashboard() {
  const { user } = useAuth();
  const { cases, questions } = useCaseStore();

  const [query, setQuery] = useState("");
  const [file, setFile] = useState(null);
  const [preview, setPreview] = useState(null);
  const [dragging, setDragging] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [activeId, setActiveId] = useState(null);
  const [inline, setInline] = useState(null); // small talk / help / scam check (not a case)
  const [scamMessage, setScamMessage] = useState(""); // the text that was scam-checked
  const [filing, setFiling] = useState(false);
  const [sampleIdx, setSampleIdx] = useState(0);
  const inputRef = useRef(null);

  // The case on screen: whatever was last selected, else the most recent filing.
  // Falling back keeps answered questions visible after a reload without asking
  // the complainant to hunt for their own case.
  const activeCase = useMemo(
    () => cases.find((c) => c.id === activeId) || cases[0] || null,
    [cases, activeId]
  );

  const acceptFile = (f) => {
    if (!f) return;
    if (!f.type.startsWith("image/")) {
      setError("Please attach an image file (screenshot).");
      return;
    }
    setError("");
    setFile(f);
    setPreview(URL.createObjectURL(f));
  };

  const clearFile = () => {
    if (preview) URL.revokeObjectURL(preview);
    setFile(null);
    setPreview(null);
    if (inputRef.current) inputRef.current.value = "";
  };

  const onDrop = (e) => {
    e.preventDefault();
    setDragging(false);
    acceptFile(e.dataTransfer.files?.[0]);
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    if (!query.trim() && !file) {
      setError("Provide a complaint description or attach a screenshot (or both).");
      return;
    }
    setLoading(true);
    try {
      const data = await analyzeIncident({ query, file });
      // C5: greetings, general questions and scam checks are answered here and
      // never become a case; only complaints reach the cyber cell. A scam check
      // can still turn into a complaint once the user confirms a draft.
      if (data?.intent === "small_talk" || data?.intent === "help_question" ||
          data?.intent === "scam_check") {
        if (data.intent === "scam_check") setScamMessage(query.trim() || data.query);
        setInline(data);
        return;
      }
      setInline(null);
      // Persist immediately. The cyber dashboard reads the same store, so the
      // case is on their desk the moment the pipeline returns.
      const id = saveCase({
        incident: query.trim() || data?.query || "",
        result: data,
        filedBy: user?.username || "anonymous",
      });
      setActiveId(id);
    } catch (err) {
      setError(err.message || "Something went wrong.");
    } finally {
      setLoading(false);
    }
  };

  // Scam check -> the user confirmed the drafted complaint: file it (router skipped).
  const fileDraft = async (draft) => {
    setFiling(true);
    setError("");
    try {
      const data = await analyzeIncident({ query: draft, intent: "complaint", origin: "scam_check" });
      setInline(null);
      const id = saveCase({
        incident: draft,
        result: data,
        filedBy: user?.username || "anonymous",
      });
      setActiveId(id);
    } catch (err) {
      setError(err.message || "Something went wrong.");
    } finally {
      setFiling(false);
    }
  };

  const ask = (step, text) =>
    askQuestion({
      caseId: activeCase.id,
      step,
      track: "consumer",
      text,
      askedBy: user?.username || "anonymous",
    });

  return (
    <div className="cyber-bg min-h-screen">
      <Navbar />

      <main className="mx-auto max-w-6xl px-5 py-8">
        <div className="mb-6">
          <h2 className="text-xl font-semibold text-white">File an Incident</h2>
          <p className="mt-1 text-sm text-slate-400">
            Describe the cybercrime and/or attach a screenshot. You will get the
            actions to take right now, each one cited to the authority that
            published it. Anything you do not understand can be sent straight to
            the cybercrime team.
          </p>
        </div>

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          {/* ---- Input form ---- */}
          <div className="space-y-6">
            <form onSubmit={handleSubmit} className="glass rounded-2xl p-5 sm:p-6">
              <div className="mb-2 flex items-center justify-between">
                <label className="text-xs font-medium uppercase tracking-wider text-slate-400">
                  Complaint narrative
                </label>
                <button
                  type="button"
                  onClick={() => {
                    setQuery(SAMPLES[sampleIdx % SAMPLES.length]);
                    setSampleIdx(sampleIdx + 1);
                  }}
                  className="text-xs text-cyan-400 hover:text-cyan-300"
                >
                  Insert sample ({(sampleIdx % SAMPLES.length) + 1}/{SAMPLES.length})
                </button>
              </div>
              <textarea
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                rows={7}
                placeholder="Describe what happened — who contacted you, what was requested, amounts, platforms involved…"
                className="glow-ring mb-5 w-full resize-y rounded-lg border border-white/10 bg-ink-900/60 px-3.5 py-3 text-sm leading-relaxed text-white placeholder:text-slate-500"
              />

              <label className="mb-2 block text-xs font-medium uppercase tracking-wider text-slate-400">
                Evidence screenshot
              </label>

              {!preview ? (
                <div
                  onDragOver={(e) => {
                    e.preventDefault();
                    setDragging(true);
                  }}
                  onDragLeave={() => setDragging(false)}
                  onDrop={onDrop}
                  onClick={() => inputRef.current?.click()}
                  className={`flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed px-4 py-8 text-center transition ${
                    dragging
                      ? "border-cyan-400/70 bg-cyan-400/5"
                      : "border-white/15 hover:border-cyan-400/40 hover:bg-white/[0.03]"
                  }`}
                >
                  <svg
                    className="mb-2 h-8 w-8 text-slate-400"
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="1.6"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  >
                    <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" />
                    <path d="M17 8l-5-5-5 5" />
                    <path d="M12 3v12" />
                  </svg>
                  <p className="text-sm text-slate-300">
                    <span className="text-cyan-400">Click to upload</span> or drag & drop
                  </p>
                  <p className="mt-1 text-xs text-slate-500">PNG, JPG or WEBP</p>
                </div>
              ) : (
                <div className="relative overflow-hidden rounded-xl border border-white/10">
                  <img
                    src={preview}
                    alt="Evidence preview"
                    className="max-h-64 w-full bg-black/40 object-contain"
                  />
                  <div className="flex items-center justify-between gap-3 border-t border-white/10 bg-ink-900/70 px-3 py-2">
                    <span className="truncate text-xs text-slate-300">{file?.name}</span>
                    <button
                      type="button"
                      onClick={clearFile}
                      className="shrink-0 rounded-md border border-white/10 px-2 py-1 text-xs text-slate-300 hover:border-rose-400/40 hover:text-rose-200"
                    >
                      Remove
                    </button>
                  </div>
                </div>
              )}
              <input
                ref={inputRef}
                type="file"
                accept="image/*"
                className="hidden"
                onChange={(e) => acceptFile(e.target.files?.[0])}
              />

              {error && (
                <div className="mt-5 rounded-lg border border-rose-500/30 bg-rose-500/10 px-3.5 py-2.5 text-sm text-rose-200">
                  {error}
                </div>
              )}

              <button
                type="submit"
                disabled={loading}
                className="glow-ring mt-5 flex w-full items-center justify-center gap-2 rounded-lg bg-gradient-to-r from-cyan-500 to-violet-500 px-4 py-2.5 text-sm font-semibold text-ink-950 shadow-[0_0_24px_rgba(34,211,238,0.3)] transition hover:brightness-110 disabled:cursor-not-allowed disabled:opacity-60"
              >
                {loading ? (
                  <>
                    <Spinner /> Analyzing…
                  </>
                ) : (
                  <>Run Triage Analysis</>
                )}
              </button>
            </form>

            {cases.length > 0 && (
              <CaseHistory
                cases={cases}
                questions={questions}
                activeId={activeCase?.id}
                onSelect={(id) => {
                  setInline(null);
                  setActiveId(id);
                }}
              />
            )}
          </div>

          {/* ---- Victim-facing report ---- */}
          <section className="glass flex min-h-[22rem] flex-col rounded-2xl p-5 sm:p-6 lg:sticky lg:top-24 lg:max-h-[calc(100vh-8rem)] lg:self-start">
            <div className="mb-3 flex items-center justify-between gap-3">
              <h3 className="text-sm font-semibold uppercase tracking-wider text-slate-300">
                What You Should Do Now
              </h3>
              {activeCase && (
                <span className="shrink-0 text-[11px] text-slate-500">
                  filed {formatWhen(activeCase.createdAt)}
                </span>
              )}
            </div>

            <div className="thin-scroll flex-1 overflow-y-auto">
              {loading && <LoadingState />}
              {!loading && inline && inline.intent === "scam_check" && (
                <ScamCheck
                  key={inline.p2?.clean_text}
                  data={inline}
                  message={scamMessage}
                  onFileComplaint={fileDraft}
                  filing={filing}
                />
              )}
              {!loading && inline && inline.intent !== "scam_check" && <InlineAnswer data={inline} />}
              {!loading && inline && error && (
                <p className="mt-3 text-sm text-rose-300">{error}</p>
              )}
              {!loading && !inline && !activeCase && !error && (
                <EmptyPanel
                  title="Your action plan will appear here."
                  hint="Cited to RBI, I4C, NPCI and CERT-In"
                />
              )}
              {!loading && !inline && activeCase && (
                <VictimReport
                  record={activeCase}
                  questions={questionsForCase(questions, activeCase.id)}
                  onAsk={ask}
                />
              )}
              {!loading && !activeCase && error && (
                <div className="mt-6 rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-200">
                  {error}
                </div>
              )}
            </div>
          </section>
        </div>
      </main>
    </div>
  );
}

/** The complainant's own filings, so answers survive a reload. */
function CaseHistory({ cases, questions, activeId, onSelect }) {
  return (
    <div className="glass rounded-2xl p-5">
      <SectionLabel>Your filed cases</SectionLabel>
      <ul className="space-y-2">
        {cases.map((c) => {
          const mine = questionsForCase(questions, c.id);
          const answered = mine.filter((q) => !isPending(q)).length;
          const active = c.id === activeId;
          return (
            <li key={c.id}>
              <button
                type="button"
                onClick={() => onSelect(c.id)}
                className={`w-full rounded-lg border px-3 py-2.5 text-left transition ${
                  active
                    ? "border-cyan-400/40 bg-cyan-400/10"
                    : "border-white/10 bg-white/[0.03] hover:border-white/20"
                }`}
              >
                <p className="truncate text-sm text-slate-200">
                  {c.result?.threat_classification || "Triage report"}
                </p>
                <p className="mt-0.5 truncate text-xs text-slate-500">{c.incident}</p>
                <div className="mt-1.5 flex flex-wrap items-center gap-2 text-[11px] text-slate-500">
                  <span>{formatWhen(c.createdAt)}</span>
                  {mine.length > 0 && (
                    <span className="text-slate-400">
                      {mine.length} question{mine.length === 1 ? "" : "s"}
                      {answered > 0 && (
                        <span className="text-emerald-400"> · {answered} answered</span>
                      )}
                    </span>
                  )}
                </div>
              </button>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

function VictimReport({ record, questions, onAsk }) {
  const r = record.result || {};
  const steps = r.consumer_mitigation_steps || [];
  const general = generalQuestions(questions, record.id);

  if (!steps.length && !r.threat_classification) {
    return (
      <div className="mt-6 rounded-lg border border-amber-500/30 bg-amber-500/10 px-4 py-3 text-sm text-amber-200">
        The pipeline returned no guidance for this input. Try adding more detail
        about what happened.
      </div>
    );
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center gap-2">
        {r.case_id && (
          <Chip className="border-emerald-400/30 bg-emerald-400/10 text-emerald-300">
            sent to cyber cell · case {r.case_id}
          </Chip>
        )}
        {questions.length > 0 && (
          <Chip className="border-white/10 bg-white/5 text-slate-300">
            {questions.length} question{questions.length === 1 ? "" : "s"} raised
          </Chip>
        )}
      </div>

      {r.threat_classification && (
        <div>
          <SectionLabel>What happened to you</SectionLabel>
          <div className="inline-flex items-center gap-2 rounded-lg border border-cyan-400/30 bg-cyan-400/10 px-3 py-2 text-sm font-semibold text-cyan-200">
            <span className="h-2 w-2 rounded-full bg-cyan-400 shadow-[0_0_8px_rgba(34,211,238,0.8)]" />
            {r.threat_classification}
          </div>
        </div>
      )}

      <TriageAnswer triage={r.triage_citizen} title="What you should do now" />

      {steps.length > 0 && (
        <StepList
          title={r.triage_citizen ? "The official steps behind this advice" : "Your action plan"}
          subtitle="Work through these in order. The first few are the ones that decide whether the money can still be recovered."
          steps={steps}
          accent="cyan"
          renderStepExtra={(step) => (
            <StepThread
              step={step}
              questions={questionsForStep(questions, record.id, step)}
              onAsk={(text) => onAsk(step, text)}
            />
          )}
        />
      )}

      {/* Anything not tied to a single step. */}
      <div className="rounded-xl border border-white/10 bg-white/[0.03] p-4">
        <SectionLabel>Still unsure about something?</SectionLabel>
        <p className="mb-1 text-xs text-slate-500">
          Ask the cybercrime team directly. Your question and their reply stay
          attached to this case.
        </p>
        <AskBox
          compact={false}
          onAsk={(text) => onAsk(null, text)}
          placeholder="e.g. The bank says the three-day window has passed — what are my options now?"
        />
        {general.length > 0 && (
          <div className="mt-3 space-y-2">
            {general.map((q) => (
              <QuestionCard key={q.id} question={q} showStepAnchor={false} />
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

/** Ask affordance plus the thread already attached to one step. */
function StepThread({ step, questions, onAsk }) {
  // Steps resolved from a corpus have a stable reference_id, which is what a
  // question is anchored by. A model-written step has none, so a question on it
  // could not be routed back to the right item — the general box covers those.
  if (!step.reference_id) return null;

  return (
    <div>
      <AskBox onAsk={onAsk} />
      {questions.length > 0 && (
        <div className="mt-2 space-y-2">
          {questions.map((q) => (
            <QuestionCard key={q.id} question={q} showStepAnchor={false} />
          ))}
        </div>
      )}
    </div>
  );
}

function LoadingState() {
  return (
    <div className="space-y-3 py-2">
      <div className="flex items-center gap-2 text-sm text-cyan-300">
        <Spinner tone="light" /> Understanding your message, classifying, and matching official playbooks…
      </div>
      {[...Array(5)].map((_, i) => (
        <div
          key={i}
          className="h-3 animate-pulse rounded bg-white/5"
          style={{ width: `${90 - i * 8}%` }}
        />
      ))}
    </div>
  );
}
