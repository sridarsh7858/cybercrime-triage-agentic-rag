/**
 * The question widgets both dashboards share.
 *
 * A question is written on the victim side and answered on the cyber-cell side,
 * but it is displayed identically in both places — the victim must see exactly
 * the text the cyber cell is reading, or the two views tell different stories
 * about the same case.
 */

import { useState } from "react";
import { formatWhen } from "../lib/caseStore";

/** Amber = waiting on the cyber cell. Emerald = answered. */
export function StatusPill({ answered }) {
  return answered ? (
    <span className="rounded border border-emerald-400/30 bg-emerald-400/10 px-1.5 py-0.5 text-[11px] font-medium text-emerald-300">
      Answered
    </span>
  ) : (
    <span className="rounded border border-amber-400/30 bg-amber-400/10 px-1.5 py-0.5 text-[11px] font-medium text-amber-300">
      Awaiting cyber cell
    </span>
  );
}

/**
 * One question with its answer (or its pending state).
 *
 * `onAnswer` is supplied only by the cybercrime dashboard; passing it turns the
 * card into a repliable one. The victim view leaves it undefined and therefore
 * gets a read-only card.
 */
export function QuestionCard({ question, onAnswer, showStepAnchor = true }) {
  const [draft, setDraft] = useState("");
  const answered = Boolean(question.answer);

  const submit = (e) => {
    e.preventDefault();
    if (!draft.trim()) return;
    onAnswer(question.id, draft);
    setDraft("");
  };

  return (
    <div className="rounded-lg border border-white/10 bg-black/20 p-3">
      <div className="mb-1.5 flex flex-wrap items-center gap-2">
        <StatusPill answered={answered} />
        <span className="text-[11px] text-slate-500">
          {question.askedBy} · {formatWhen(question.askedAt)}
        </span>
        {showStepAnchor && question.stepRef && (
          <span className="rounded border border-white/10 bg-white/5 px-1.5 py-0.5 font-mono text-[11px] text-slate-400">
            on {question.stepRef}
          </span>
        )}
      </div>

      {/* The step the question was raised against. Without it a reply in the
          cyber inbox is answering a question with no referent. */}
      {showStepAnchor && question.stepText && (
        <p className="mb-2 border-l-2 border-slate-600/60 pl-2.5 text-xs italic leading-relaxed text-slate-500">
          {question.stepText}
        </p>
      )}

      <p className="text-sm leading-relaxed text-slate-200">{question.text}</p>

      {answered ? (
        <div className="mt-2.5 rounded-md border border-emerald-400/20 bg-emerald-400/[0.06] px-3 py-2">
          <p className="mb-1 text-[11px] font-semibold uppercase tracking-[0.18em] text-emerald-400/80">
            Cyber cell response
          </p>
          <p className="text-sm leading-relaxed text-slate-200">{question.answer}</p>
          <p className="mt-1.5 text-[11px] text-slate-500">
            {question.answeredBy} · {formatWhen(question.answeredAt)}
          </p>
        </div>
      ) : onAnswer ? (
        <form onSubmit={submit} className="mt-2.5">
          <textarea
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            rows={3}
            placeholder="Reply to the complainant…"
            className="glow-ring w-full resize-y rounded-md border border-white/10 bg-ink-900/60 px-3 py-2 text-sm text-white placeholder:text-slate-500"
          />
          <button
            type="submit"
            disabled={!draft.trim()}
            className="glow-ring mt-2 rounded-md border border-violet-400/40 bg-violet-500/15 px-3 py-1.5 text-xs font-semibold text-violet-200 transition hover:bg-violet-500/25 disabled:cursor-not-allowed disabled:opacity-50"
          >
            Send response
          </button>
        </form>
      ) : (
        <p className="mt-2 text-xs text-slate-500">
          Forwarded to the cybercrime team. Their response will appear here.
        </p>
      )}
    </div>
  );
}

/**
 * Composer for raising a question. Collapsed to a link until clicked so a step
 * list of seven items does not become seven textareas.
 */
export function AskBox({ onAsk, label = "Ask about this step", placeholder, compact = true }) {
  const [open, setOpen] = useState(!compact);
  const [draft, setDraft] = useState("");

  const submit = (e) => {
    e.preventDefault();
    if (!draft.trim()) return;
    onAsk(draft);
    setDraft("");
    if (compact) setOpen(false);
  };

  if (!open) {
    return (
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="mt-1.5 inline-flex items-center gap-1 text-[11px] font-medium text-cyan-400 transition hover:text-cyan-300"
      >
        <svg
          className="h-3.5 w-3.5"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
          strokeLinecap="round"
          strokeLinejoin="round"
        >
          <circle cx="12" cy="12" r="10" />
          <path d="M9.09 9a3 3 0 0 1 5.83 1c0 2-3 3-3 3" />
          <path d="M12 17h.01" />
        </svg>
        {label}
      </button>
    );
  }

  return (
    <form onSubmit={submit} className="mt-2">
      <textarea
        value={draft}
        onChange={(e) => setDraft(e.target.value)}
        rows={3}
        autoFocus
        placeholder={placeholder || "What is unclear about this step?"}
        className="glow-ring w-full resize-y rounded-md border border-white/10 bg-ink-900/60 px-3 py-2 text-sm text-white placeholder:text-slate-500"
      />
      <div className="mt-2 flex items-center gap-2">
        <button
          type="submit"
          disabled={!draft.trim()}
          className="glow-ring rounded-md border border-cyan-400/40 bg-cyan-500/15 px-3 py-1.5 text-xs font-semibold text-cyan-200 transition hover:bg-cyan-500/25 disabled:cursor-not-allowed disabled:opacity-50"
        >
          Send to cybercrime team
        </button>
        {compact && (
          <button
            type="button"
            onClick={() => {
              setDraft("");
              setOpen(false);
            }}
            className="text-xs text-slate-500 hover:text-slate-300"
          >
            Cancel
          </button>
        )}
      </div>
    </form>
  );
}
