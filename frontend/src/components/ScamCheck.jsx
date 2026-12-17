/**
 * Scam check -> (optionally) complaint.
 *
 *  1. verdict + the warning signs found + the known scam pattern it matches
 *     (RAG over the scam-pattern library) + cited "do now" steps
 *  2. follow-up questions: did you click / share / pay / install / send documents?
 *  3a. no  -> report on Chakshu, keep a screenshot (saved as a scam report)
 *  3b. yes -> an LLM draft of the complaint, written only from the message and
 *             the answers; the user edits and confirms it before it is filed.
 */

import { useState } from "react";
import { convertScam } from "../api/client";
import { Chip, SectionLabel, Spinner, StepList } from "./ReportPrimitives";

const VERDICT = {
  likely_scam: {
    title: "This looks like a scam",
    style: "border-rose-400/40 bg-rose-500/10 text-rose-100",
  },
  suspicious: {
    title: "This looks suspicious",
    style: "border-amber-400/40 bg-amber-400/10 text-amber-100",
  },
  no_clear_signs: {
    title: "No known warning signs found",
    style: "border-slate-400/30 bg-white/5 text-slate-200",
  },
};

export default function ScamCheck({ data, message, onFileComplaint, filing }) {
  const sc = data.scam || {};
  const v = VERDICT[sc.verdict] || VERDICT.no_clear_signs;
  const [answers, setAnswers] = useState({});
  const [result, setResult] = useState(null);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const toggle = (id) => setAnswers((a) => ({ ...a, [id]: !a[id] }));
  const setField = (id, value) => setAnswers((a) => ({ ...a, [id]: value }));

  const submit = async () => {
    setBusy(true);
    setError("");
    try {
      const out = await convertScam({ message, answers });
      setResult(out);
      if (out.action === "draft") setDraft(out.draft || "");
    } catch (e) {
      setError(e.message || "Something went wrong.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-5">
      <Chip className="border-amber-400/30 bg-amber-400/10 text-amber-300">
        scam check · not filed as a complaint
      </Chip>

      <div className={`rounded-xl border px-4 py-3 ${v.style}`}>
        <p className="text-sm font-semibold">{v.title}</p>
        <p className="mt-1 text-sm leading-relaxed opacity-90">{sc.message}</p>
      </div>

      {sc.signs?.length > 0 && (
        <div>
          <SectionLabel>Warning signs we found</SectionLabel>
          <ul className="space-y-1.5">
            {sc.signs.map((s) => (
              <li key={s.id} className="flex gap-2 text-sm text-slate-300">
                <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-rose-400" />
                {s.text}
              </li>
            ))}
          </ul>
        </div>
      )}

      {sc.patterns?.length > 0 && (
        <div>
          <SectionLabel>Matches a known scam</SectionLabel>
          {sc.patterns.map((p) => (
            <div key={p.id} className="mb-2 rounded-lg border border-white/10 bg-white/[0.03] px-3 py-2">
              <p className="text-sm font-semibold text-slate-100">{p.name}</p>
              <p className="mt-1 text-xs leading-relaxed text-slate-400">{p.description}</p>
              {(sc.pattern_sources || [])
                .filter((s) => s.pattern === p.id)
                .map((s) => (
                  <a key={s.url} href={s.url} target="_blank" rel="noreferrer"
                     className="mt-1 block text-[11px] text-cyan-400 hover:text-cyan-300">
                    Official advisory: {s.authority} - {s.title}
                  </a>
                ))}
            </div>
          ))}
        </div>
      )}

      {sc.steps?.length > 0 && (
        <StepList title="What to do" subtitle="Official guidance, each step cited." steps={sc.steps} accent="cyan" />
      )}

      {/* ---- Follow-up: did anything happen? ---- */}
      {!result && (
        <div className="rounded-xl border border-white/10 bg-white/[0.03] p-4">
          <SectionLabel>Did any of this happen?</SectionLabel>
          <div className="space-y-2">
            {(sc.followup_questions || []).map((q) => (
              <label key={q.id} className="flex cursor-pointer items-start gap-2.5 text-sm text-slate-200">
                <input
                  type="checkbox"
                  checked={!!answers[q.id]}
                  onChange={() => toggle(q.id)}
                  className="mt-0.5 h-4 w-4 accent-cyan-500"
                />
                {q.text}
              </label>
            ))}
          </div>
          {answers.paid_money && (
            <input
              value={answers.amount || ""}
              onChange={(e) => setField("amount", e.target.value)}
              placeholder="How much? e.g. Rs 5000"
              className="mt-3 w-full rounded-lg border border-white/10 bg-ink-900/60 px-3 py-2 text-sm text-white placeholder:text-slate-500"
            />
          )}
          {Object.keys(answers).some((k) => answers[k] === true) && (
            <>
              <input
                value={answers.when || ""}
                onChange={(e) => setField("when", e.target.value)}
                placeholder="When? e.g. today 3 pm, yesterday"
                className="mt-2 w-full rounded-lg border border-white/10 bg-ink-900/60 px-3 py-2 text-sm text-white placeholder:text-slate-500"
              />
              <textarea
                value={answers.details || ""}
                onChange={(e) => setField("details", e.target.value)}
                rows={2}
                placeholder="Anything else? (which bank or app, what you shared...)"
                className="mt-2 w-full rounded-lg border border-white/10 bg-ink-900/60 px-3 py-2 text-sm text-white placeholder:text-slate-500"
              />
            </>
          )}
          <button
            type="button"
            onClick={submit}
            disabled={busy}
            className="mt-3 flex items-center gap-2 rounded-lg border border-cyan-400/40 bg-cyan-400/10 px-3 py-2 text-sm font-medium text-cyan-200 transition hover:bg-cyan-400/20 disabled:opacity-60"
          >
            {busy ? <><Spinner tone="light" /> Checking…</> : "Continue"}
          </button>
          {error && <p className="mt-2 text-sm text-rose-300">{error}</p>}
        </div>
      )}

      {/* ---- 3a: nothing happened -> report only ---- */}
      {result?.action === "report_only" && (
        <div className="space-y-3 rounded-xl border border-emerald-400/30 bg-emerald-400/[0.06] p-4">
          <p className="text-sm text-emerald-100">{result.message}</p>
          <StepList title="Report the message" steps={result.steps} accent="cyan" />
          <p className="text-[11px] text-slate-400">
            Saved as a scam report (no complaint filed). If the same number or link shows up in other
            reports, the cyber cell will see the link.
          </p>
        </div>
      )}

      {/* ---- 3b: engaged -> confirm the drafted complaint ---- */}
      {result?.action === "draft" && (
        <div className="space-y-3 rounded-xl border border-rose-400/30 bg-rose-500/[0.06] p-4">
          <p className="text-sm text-rose-100">{result.message}</p>
          {result.steps?.length > 0 && (
            <StepList title="Do this right now" steps={result.steps} accent="cyan" />
          )}
          <SectionLabel>
            Your complaint (draft{result.source === "llm" ? ", written from your answers" : ""}) - edit before filing
          </SectionLabel>
          <textarea
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            rows={7}
            className="w-full rounded-lg border border-white/10 bg-ink-900/60 px-3 py-2.5 text-sm leading-relaxed text-white"
          />
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              disabled={filing || !draft.trim()}
              onClick={() => onFileComplaint(draft)}
              className="flex items-center gap-2 rounded-lg bg-gradient-to-r from-cyan-500 to-violet-500 px-4 py-2 text-sm font-semibold text-ink-950 transition hover:brightness-110 disabled:opacity-60"
            >
              {filing ? <><Spinner /> Filing…</> : "I confirm - file this complaint"}
            </button>
            <button
              type="button"
              onClick={() => setResult(null)}
              className="rounded-lg border border-white/10 px-3 py-2 text-sm text-slate-300 hover:border-white/20"
            >
              Change my answers
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
