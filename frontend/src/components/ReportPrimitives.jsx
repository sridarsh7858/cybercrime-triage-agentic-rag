/**
 * Presentation pieces shared by both dashboards.
 *
 * The victim view and the cyber-cell view render the same step objects with the
 * same provenance rules — only the surrounding affordances differ — so the
 * badge vocabulary and the citation line live here rather than being duplicated
 * and drifting apart.
 */

export const CONFIDENCE_STYLES = {
  high: "border-emerald-400/30 bg-emerald-400/10 text-emerald-300",
  medium: "border-amber-400/30 bg-amber-400/10 text-amber-300",
  low: "border-rose-400/30 bg-rose-400/10 text-rose-300",
  "n/a": "border-slate-400/30 bg-slate-400/10 text-slate-300",
};

export const STEP_ACCENTS = {
  cyan: "border-cyan-400/30 bg-cyan-400/10 text-cyan-300",
  violet: "border-violet-400/30 bg-violet-400/10 text-violet-300",
};

// How a step was produced. Sourced steps get a citation the reader can open;
// model-written ones are marked so they are never mistaken for official guidance.
export const ORIGIN_BADGES = {
  playbook: { label: "Sourced", style: "border-emerald-400/30 bg-emerald-400/10 text-emerald-300" },
  mitre: { label: "MITRE ATT&CK", style: "border-sky-400/30 bg-sky-400/10 text-sky-300" },
  analyst: { label: "AI analyst", style: "border-slate-400/25 bg-slate-400/10 text-slate-400" },
};

export function Spinner({ tone = "dark" }) {
  const ring =
    tone === "dark"
      ? "border-ink-950/40 border-t-ink-950"
      : "border-white/30 border-t-white";
  return <span className={`spin inline-block h-4 w-4 rounded-full border-2 ${ring}`} />;
}

export function SectionLabel({ children, className = "" }) {
  return (
    <p
      className={`mb-1.5 text-[11px] font-semibold uppercase tracking-[0.18em] text-slate-500 ${className}`}
    >
      {children}
    </p>
  );
}

/** Provenance line under a step: authority, instrument, and a link to it. */
export function Citation({ step }) {
  const badge = ORIGIN_BADGES[step.origin] || ORIGIN_BADGES.analyst;
  return (
    <div className="mt-1.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-[11px]">
      <span className={`rounded border px-1.5 py-0.5 font-medium ${badge.style}`}>
        {badge.label}
      </span>
      {step.reference_id && (
        <span className="font-mono text-slate-500">{step.reference_id}</span>
      )}
      {step.authority && <span className="text-slate-500">{step.authority}</span>}
      {step.cite && <span className="text-slate-600">· {step.cite}</span>}
      {step.url && (
        <a
          href={step.url}
          target="_blank"
          rel="noreferrer noopener"
          title={step.source || step.url}
          className="text-cyan-500 underline decoration-dotted underline-offset-2 hover:text-cyan-300"
        >
          source
        </a>
      )}
    </div>
  );
}

/**
 * A titled, numbered list of steps.
 *
 * `renderStepExtra(step, index)` hangs additional UI under a step — the victim
 * dashboard uses it for the "ask about this step" composer and the resulting
 * thread; the cyber dashboard uses it to surface what was asked. Passing
 * nothing gives a plain read-only list.
 */
export function StepList({ title, subtitle, steps, accent = "cyan", renderStepExtra }) {
  const badge = STEP_ACCENTS[accent] || STEP_ACCENTS.cyan;
  return (
    <div>
      <SectionLabel className="mb-2">{title}</SectionLabel>
      {subtitle && <p className="-mt-1 mb-2.5 text-xs text-slate-500">{subtitle}</p>}
      <ol className="space-y-3">
        {steps.map((step, i) => {
          const newPhase = step.phaseName && step.phaseName !== steps[i - 1]?.phaseName;
          return (
            <li key={step.reference_id || i}>
              {newPhase && (
                <p className={`mb-2 ${i ? "mt-4" : ""} text-[11px] font-semibold uppercase tracking-wider ${
                  step.phase === "immediate" ? "text-rose-300" : "text-slate-400"}`}>
                  {step.phaseName}
                </p>
              )}
              <div className="flex gap-3 text-sm leading-relaxed">
                <span
                  className={`mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full border text-[11px] font-semibold ${badge}`}
                >
                  {i + 1}
                </span>
                <div className="min-w-0 flex-1">
                  {step.conditional && step.condition && (
                    <span className="mr-1.5 rounded border border-amber-400/30 bg-amber-400/10 px-1.5 py-0.5 text-[11px] text-amber-300">
                      {step.condition}
                    </span>
                  )}
                  <span className="text-slate-200">{step.text}</span>
                  <Citation step={step} />
                  {renderStepExtra?.(step, i)}
                </div>
              </div>
            </li>
          );
        })}
      </ol>
    </div>
  );
}

/** Small pill used for confidence / route / counts. */
export function Chip({ children, className = "" }) {
  return (
    <span
      className={`rounded-full border px-2.5 py-1 text-xs ${
        className || "border-white/10 bg-white/5 text-slate-300"
      }`}
    >
      {children}
    </span>
  );
}

export function EmptyPanel({ title, hint, icon = "doc" }) {
  const paths = {
    doc: (
      <>
        <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
        <path d="M14 2v6h6" />
        <path d="M16 13H8M16 17H8M10 9H8" />
      </>
    ),
    inbox: (
      <>
        <path d="M22 12h-6l-2 3h-4l-2-3H2" />
        <path d="M5.45 5.11 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z" />
      </>
    ),
  };
  return (
    <div className="flex h-full flex-col items-center justify-center py-10 text-center">
      <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-xl border border-white/10 bg-white/5 text-slate-400">
        <svg
          className="h-6 w-6"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.6"
          strokeLinecap="round"
          strokeLinejoin="round"
        >
          {paths[icon] || paths.doc}
        </svg>
      </div>
      <p className="text-sm text-slate-400">{title}</p>
      {hint && <p className="mt-1 text-xs text-slate-500">{hint}</p>}
    </div>
  );
}
