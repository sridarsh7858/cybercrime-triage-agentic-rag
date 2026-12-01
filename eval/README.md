# Evaluation harness

Everything needed to regenerate the paper's numbers. Nothing here is imported by
the running API — `app/` is untouched by evaluation.

```
eval/
  taxonomy.py    the 7 / 28 label space + free-text -> label normaliser
  probes.py      hand-authored OCR, adversarial and non-incident cases
  dataset.py     builds testset.jsonl (stratified held-out sample + probes)
  variants.py    instrumented graph, one build per ablation arm
  run_eval.py    executes case x arm x seed, appends raw output to runs/
  metrics.py     scores a results file, prints tables, writes report/*.tex
```

## Quickstart

```bash
# 0. Ollama must be running with llama3.2 and nomic-embed-text pulled.

# 1. Build the frozen bench (314 cases). Already committed; rebuild only to change it.
python -m eval.dataset --per-sub 10 --seed 20260802

# 2. Smoke test (~3 min) before committing to a long run.
python -m eval.run_eval --arms full --seeds 1 --limit 8 --out eval/runs/smoke.jsonl --overwrite
python -m eval.metrics --results eval/runs/smoke.jsonl

# 3. Headline arms, full bench, 3 repeats (~5 h). Resumable — safe to interrupt.
python -m eval.run_eval --arms full linear --seeds 1 2 3

# 4. Ablations on a stratified quarter, 1 repeat (~2 h). Same results file.
python -m eval.run_eval --arms no_sanitize no_grade no_critic no_playbook \
    --seeds 1 --per-sub-limit 3

# 5. Score everything and emit the LaTeX.
python -m eval.metrics
```

`run_eval` is append-only and keyed by `(case_id, arm, seed)`, so re-running
skips work already done. Kill it and restart it freely.

## The bench

| Subset | n | Source | What it measures |
|---|---|---|---|
| `heldout` | 280 | 10 per sub-category, sampled from the corpus | retrieval, classification |
| `ocr` | 10 | authored screenshot dumps | Node A, UI-noise misattribution |
| `adversarial` | 12 | authored negations / timelines | Node D, negation adherence |
| `non_incident` | 12 | greetings, small talk | Node B routing, compute saving |

Held-out gold labels are the corpus's own `sub_category` / `primary_category`
metadata — no hand annotation. The 28 sub-categories are balanced
(8,600–14,333 rows each), so random-guess baselines are exactly 3.6% (28-way)
and 14.3% (7-way) and can be quoted directly.

The authored probes are the exception: they are written by the author, and the
paper must say so. They measure guardrail behaviour, not accuracy on a natural
distribution. If a second annotator reviews them, report Cohen's κ.

## Ablation arms

| Arm | Change | Isolates |
|---|---|---|
| `full` | none — the deployed graph | — |
| `no_sanitize` | Node A → naive concatenation | OCR sanitation |
| `no_grade` | Node D removed | document grader |
| `no_critic` | Node F removed | hallucination critic |
| `no_playbook` | Node G → LLM-generated steps | sourced remediation |
| `linear` | retrieve → stuff → generate, one call | the whole agentic design |

## Metrics, and two deliberate choices

**Recall@k is not reported.** Relevance here is label-derived, and every
sub-category has 8,600–14,333 members, so Recall@4 is bounded above by 0.0005
and carries no information. The harness reports **Precision@4, Hit-Rate@4, MRR
and nDCG@4**, which are well-defined under a label-derived judgement. Say this
in the paper; a reviewer expecting Recall@k needs to see the omission was
reasoned.

**Self-retrieval is excluded.** Held-out complaints remain in the index —
re-indexing 300,999 documents minus a sample is impractical on the target
hardware. `variants.py` over-fetches and drops any document whose
`complaint_id` matches the query's own. This is exact (`complaint_id` is unique
across all 300,999 rows), but near-duplicates of a held-out complaint can still
be retrieved. Report that as a stated limitation.

**Label normalisation.** Node E emits free text; the corpus has fixed labels.
`taxonomy.normalize` maps one to the other in two stages: a regex alias table
(high precision, no model), then cosine-nearest of the 28 canonical label
descriptions using the retriever's own embedding model. No LLM judge is
involved in the headline accuracy, so no judge bias enters it. The per-stage
counts are printed — report them, because a reviewer will ask how much of the
accuracy rests on the alias table.

Predictions that resolve below `MIN_SIMILARITY` are recorded `__unmapped__` and
counted as errors, which is the operationally correct treatment: a
classification the taxonomy cannot route is a failed triage.

## Output

`eval/report/` gets:

- `table_ablation.tex` — the headline table
- `table_retrieval.tex` — P@4 / MRR / nDCG@4, strict and lenient
- `table_guardrails.tex` — leakage, misattribution, negation, citations
- `confusion_primary_full.csv` — 7×7 confusion matrix
- `fig_confusion_primary.png` — rendered only if matplotlib is installed
  (`pip install matplotlib`); the CSV is always written

## Reproducibility

Pin and report: `llama3.2` and `nomic-embed-text` digests (`ollama list
--digests`), `TOP_K=4`, temperatures 0 / 0.2, `num_predict` 256 / 384, the
ChromaDB snapshot, the playbook corpus commit, and `--seed 20260802` for the
bench sample. Each repeat sets Ollama's sampling seed, but the generator runs at
temperature 0.2 — report mean ± σ across repeats, never a single run.
