import { useState } from "react";
import { SectionLabel, Chip } from "./ReportPrimitives";

/**
 * The RAG triage answer: sentences written by the LLM from retrieved passages only.
 * Every sentence shows its citations; a citation opens the official passage it came from.
 * Sentences the safety rules added word for word are marked.
 *
 * triage = { sentences: [{text, cites, safety?}], passages: {id: {...}}, source,
 *            guard_log, reranked, query }
 */
export default function TriageAnswer({ triage, title, accent = "cyan", showDebug = false }) {
  const [open, setOpen] = useState(null);
  if (!triage?.sentences?.length) return null;
  const passages = triage.passages || {};
  const ids = [];
  triage.sentences.forEach((s) => s.cites.forEach((c) => !ids.includes(c) && ids.push(c)));
  const num = (c) => ids.indexOf(c) + 1;
  const ring = accent === "violet" ? "border-violet-400/30 bg-violet-400/[0.06]" : "border-cyan-400/30 bg-cyan-400/[0.06]";
  const tag = accent === "violet" ? "text-violet-300 hover:bg-violet-400/20" : "text-cyan-300 hover:bg-cyan-400/20";

  return (
    <div className={`rounded-xl border p-4 ${ring}`}>
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <SectionLabel className="!mb-0">{title}</SectionLabel>
        <Chip className="border-white/10 bg-white/5 text-slate-400">
          {triage.source === "llm" ? "written by the LLM from official sources" : "official steps, word for word"}
        </Chip>
        {triage.reranked && <Chip className="border-white/10 bg-white/5 text-slate-500">hybrid + rerank</Chip>}
      </div>

      <ol className="space-y-2">
        {triage.sentences.map((s, i) => (
          <li key={i} className="text-sm leading-relaxed text-slate-200">
            {s.safety && (
              <span className="mr-1.5 rounded bg-amber-400/15 px-1.5 py-0.5 text-[10px] font-semibold uppercase text-amber-300">
                must do
              </span>
            )}
            {s.text}
            {s.cites.map((c) => (
              <button
                key={c}
                type="button"
                onClick={() => setOpen(open === c ? null : c)}
                className={`ml-1 rounded px-1 align-super text-[10px] font-bold ${tag}`}
                title={passages[c] ? `${passages[c].authority} - ${passages[c].title}` : c}
              >
                [{num(c)}]
              </button>
            ))}
          </li>
        ))}
      </ol>

      {open && passages[open] && (
        <div className="mt-3 rounded-lg border border-white/10 bg-black/30 p-3 text-xs text-slate-300">
          <p className="mb-1 font-semibold text-slate-200">
            [{num(open)}] {passages[open].authority} · {passages[open].title} · {passages[open].cite}
          </p>
          <p className="whitespace-pre-line leading-relaxed text-slate-400">{passages[open].text}</p>
          {passages[open].url && (
            <a href={passages[open].url} target="_blank" rel="noreferrer" className="mt-1 inline-block text-cyan-300 underline">
              open official source
            </a>
          )}
        </div>
      )}

      <div className="mt-3 border-t border-white/10 pt-2">
        <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">Sources</p>
        <ul className="mt-1 space-y-0.5 text-[11px] text-slate-400">
          {ids.map((c) => (
            <li key={c}>
              [{num(c)}] {passages[c]?.authority} · {passages[c]?.title} · {passages[c]?.cite}{" "}
              <span className="font-mono text-slate-600">({c})</span>
            </li>
          ))}
        </ul>
      </div>

      {showDebug && triage.guard_log?.length > 0 && (
        <details className="mt-2 text-[11px] text-slate-500">
          <summary className="cursor-pointer">guard log ({triage.guard_log.length})</summary>
          <ul className="mt-1 list-disc pl-4">
            {triage.guard_log.map((g, i) => <li key={i}>{g}</li>)}
          </ul>
          {triage.query && <p className="mt-1">search query: {triage.query}</p>}
        </details>
      )}
    </div>
  );
}
