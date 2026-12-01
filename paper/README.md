# Paper

`main.tex` — IEEE conference format (IEEEtran), targeting 6 pages.

## Compiling

There is no LaTeX toolchain on this machine, so compile on Overleaf:

1. New Project → Upload Project → upload `main.tex` (that is the whole
   submission; the bibliography is an inline `thebibliography`, so there is no
   `.bib` to manage and no BibTeX pass to get wrong).
2. Overleaf ships `IEEEtran.cls`, so `\documentclass[conference]{IEEEtran}`
   resolves with no further setup.
3. Compile with pdfLaTeX. Two passes resolve the `\ref`s.

To build locally instead, install TeX Live or MiKTeX and run
`pdflatex main && pdflatex main`.

## Status

Sections written and complete: abstract, keywords, introduction, related work
(literature survey), system design, evaluation methodology, limitations,
conclusion, references.

**Results are not written.** Every results figure is a red `[pending]` marker.
The evaluation sweep was still running when the draft was written, so no number
appears in the paper that has not been measured. Fill them in by regenerating
the tables:

```bash
python -m eval.metrics
```

which writes `eval/report/table_ablation.tex`, `table_retrieval.tex` and
`table_guardrails.tex`. Paste those in verbatim over the placeholder tables
rather than transcribing numbers by hand.

Do not submit while any `[pending]` remains. `\TBD` is defined at the top of
`main.tex` and renders in red specifically so a stray one is impossible to miss
in the PDF.

## References

25 references, all verified against a primary source (publisher page, ACL
Anthology, arXiv abstract page, or DOI resolution) rather than recalled. Every
one is cited in the body — checked programmatically, no orphans and no
duplicate keys.

Twelve are from 2024–2026 and carry the literature survey:

| # | Work | Year | Venue |
|---|---|---|---|
| 1 | Rani et al., Hinglish cybercrime complaint classification | 2024 | arXiv:2412.16614 |
| 2 | Gupta et al., UPI fraud detection via deep learning | 2024 | IEEE ACROSET |
| 3 | Jain et al., smishing detection with BERT | 2025 | SN Computer Science 6(2) |
| 4 | Yan et al., Corrective RAG | 2024 | arXiv:2401.15884 |
| 5 | Asai et al., Self-RAG | 2024 | ICLR (oral) |
| 6 | Es et al., RAGAs | 2024 | EACL System Demos |
| 7 | Park et al., LRAGE | 2025 | arXiv:2504.01840 |
| 8 | Magesh et al., Hallucination-Free? | 2025 | J. Empirical Legal Studies 22 |
| 9 | Zhang & Zhang, RAG hallucination mitigation | 2025 | Mathematics 13(5) |
| 10 | Singh et al., Agentic RAG survey | 2025 | arXiv:2501.09136 |
| 11 | Habibzadeh et al., LLMs for SOCs | 2025 | arXiv:2509.10858 |
| 12 | Srinivas et al., AI-augmented SOC | 2025 | J. Cybersecur. Priv. 5(4) |

The remaining thirteen are the foundational citations the method rests on: RAG
(Lewis et al.), DPR, BERT, ReAct, chain-of-thought, the RAG and hallucination
surveys, Llama 3, Nomic Embed, HNSW, BM25, nDCG, and MITRE ATT&CK.

## Originality

The prose is written from this repository's own code, commit history and
engineering notes — the latency numbers, the paraphrase measurement, the
ranking regression, the preamble bug. That material does not exist anywhere
else, so there is nothing for a similarity checker to match against. Note that
AI-detection tools score writing style, not provenance, and no one can
guarantee a particular score on them; what can be guaranteed is that the
content is original to this project and every citation resolves to a real
paper.
