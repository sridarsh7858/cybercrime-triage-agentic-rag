# Cybercrime Triage AI — Agentic RAG (project context)

## Working rules
- The user writes the code themselves. Explain and guide; do not change repo code without explicit approval.
- No Claude/AI attribution anywhere in git (commits, PRs, code comments).

## Branches (2026-12-01)
- `main` + tag `phase1` = complete Phase 1 (code, eval, paper, decks). Never touch for Phase 2 work.
- `phase2` = clean slate: only docs/Phase2 plan + Python config. The user rebuilds everything step by step
  to re-learn it; guide them (explain, give pseudocode/skeletons on request), they write the code.
  Phase 1 files can be referenced with `git show phase1:<path>`.
- Dataset stays local in `data/` (gitignored); repo is PUBLIC, never commit the I4C data.

## Core concept (never changes)
"The model classifies. The playbooks prescribe." The LLM only understands/classifies the complaint;
every action shown comes from cited official playbooks (RBI, I4C, CERT-In, NPCI, DoT, SEBI, MITRE ATT&CK)
in `app/data/playbooks/`. Zero uncited actions.

## Phase 1 (current code)
- LangGraph pipeline in `app/services/agentic_rag_service.py` (7 nodes): A sanitize → B route (greeting/incident)
  → C retrieve (ChromaDB top-4) → D grade → E generate triage → F critique (revise once) → G ground_playbook (no LLM).
- Llama 3.2 3B via Ollama, nomic-embed-text, ChromaDB (`data/ChromaDB_Indian/`, ~840 MB, not in git), EasyOCR,
  FastAPI, React/Vite/Tailwind frontend (victim + cyber-cell dashboards, localStorage case store).
- Eval harness in `eval/`, paper in `paper/main.tex`.

## Phase 2 plan (proposed, NOT implemented yet)
Full write-up: `docs/Phase2_Study_Guide_v2.pdf` (30 pages, updated 2026-11-30 with the I4C dataset as C1; v1 = `Phase2_Study_Guide.pdf`).
Part B = changes C1–C14, Part C = new architecture, budget, 3-week plan. HTML source was built in a session scratchpad (temporary).
- C1 dedupe + honest eval (split by template) · C2 AWS serverless (Lambda, API Gateway, DynamoDB, S3+CloudFront, Cognito)
- C3 `LLM_PROVIDER = ollama | bedrock` (Nova Micro for A/B/D/F, Nova Lite for E/H, Titan embeddings; Claude Haiku for comparison)
- C4 reversible PII pseudonymisation node (Comprehend + regex for UPI/IFSC/UTR; token map cyber-cell only)
- C5 4-intent router: small talk / help question / scam check / complaint (only complaints reach cyber cell)
- C6 hybrid retrieval BM25 + vector → RRF → rerank → top 4
- C7 constrained labels (pick from fixed taxonomy) + fact extraction form
- C8 playbook upgrade: fix generic/always bugs, category keys, `when` conditions, time phases, non-financial crimes
- C9 node H: officer summary + priority score · C10 Textract · C11 Cognito roles (citizen / cyber_cell)
- C12 DynamoDB tables (cases, questions, pii_maps, identifiers), background processing
- C13 analytics + linked-cases graph · C14 ablations + metrics (step P/R, diversity, PII leak rate, routing acc, cost/case)
- Budget: $10 now / $30 total. Run ablations locally on Ollama; Bedrock only for headline numbers. Set budget alarms first.

## Phase 2 progress + roadmap (updated 2026-12-03)
Done (commit a847d2c on `phase2`): C1 steps 1–3. `scripts/clean_i4c.py` → `build_labels.py` (+ `i4c_taxonomy.py`) →
`split_i4c.py`. 97,997 eval rows, 29 `label_sub` classes, group-aware StratifiedGroupKFold split 71,185 / 13,406 / 13,406
(`data/i4c_cyberguard/split.csv`, frozen; the 4,159-row "hold reverse" group is forced to train). Synthetic rows are fully excluded.
Rules: tune on val, score test once; RAG index (Chroma/BM25) built from TRAIN rows only; macro-F1 headline,
reported on all test rows and excluding boilerplate, with and without `other_cyber_crime`. LLM runs use a ~1–2k stratified test sample.
**C1 step 4 DONE (2026-12-05):** `scripts/baselines.py`. C tuned on val (`baselines/run.log`): C=0.5 0.3047 · C=1 0.3136 ·
**C=2 0.3177 (winner)** · C=4 0.3148 · C=8 0.3113. Final run (`run2.log`, `baseline_report.txt`, `tfidf_lr.joblib`) TEST once:
majority macro-F1 0.013 (acc 23.7%) · **TF-IDF+LogReg macro-F1 0.301 all / 0.322 no-other / 0.298 no-boiler / 0.318 both, acc 46.2%**.
Per-class: best card_sim_swap 0.69, internet_banking 0.61, upi 0.60; zero F1 cyber_terrorism + cyber_trafficking; vishing only 0.315.
**C7 step 6 code DONE (2026-12-06, committed d3f12fb 2026-12-07):** `app/taxonomy.py` (29 ids + hand-written descriptions),
`app/services/{llm,classify,shortlist,extract,identifiers}.py`, `app/schemas/facts.py`, 22 pytest tests (`tests/`),
`scripts/eval_c7.py`, `scripts/eval_facts.py`. Ollama `format=` JSON schema with enum labels → 0% invalid labels.
Lesson: schema fields must all be `required` and described in the prompt (Ollama's model never sees the schema text).
VAL results, llama3.2 3B, 627 stratified rows (min 10/class), macro-F1 vs TF-IDF on the SAME rows (0.329):
flat 0.162 · two_step 0.173 · **shortlist k=5 0.195** (best LLM) — all far below TF-IDF. TF-IDF recall@5 = 79%.
LLM over-predicts vishing / cheating_by_impersonation (reads semantics; labels follow payment-channel conventions).
Fact form: works after the fix; grounding guards (platform in text, recency needs a time word, identifier-kind keywords).
DEFERRED (user: "evaluation later"): hand-label `data/i4c_cyberguard/c7/facts_gold.csv` (0/100 done) → `eval_facts.py score`.
Working classifier design until then: TF-IDF picks the label, LLM fills the fact form + reason.
**C8 step 7 DONE (2026-12-07, written by Claude at the user's request):** `app/data/playbooks/` = `sources.json`
(34 official sources, each with verified_on + verified_how) + `common`, `financial_fraud`, `social_media_crime`, `hacking`,
`other_crimes`, `sexual_content` .json (79 steps). `app/schemas/playbook.py`, `app/services/playbooks.py`
(`plan(label, facts)` → citizen / cyber_cell steps by phase immediate/within_24h/follow_up; match by label pattern +
`when` on the fact form; unknown fact = shown as conditional, explicit false = removed), `tests/test_playbooks.py`
(112 tests: every label has definite steps for both audiences, every step cited, no bank steps when money_lost=false,
CSAM gets "do not screenshot" not "keep screenshots"), `scripts/playbook_report.py coverage|show|urls`.
Fixed Phase 1 bugs: `generic` tag on every case, money `always` steps on non-financial cases, keyword matching,
wrong citations (KYC/credit-report/awareness steps pointed at the 2017 liability circular; Id=12032 is Digital Payment
Security Controls, not lending; 2022 lending guidelines repealed by Digital Lending Directions 2025 Id=12848).
IT Rules 3(2)(b) removal limit is now 2 hours (from 24 h, in force 20 Feb 2026, PIB PRID=2245026).
Manual browser check still needed: npci_udrm (403 to bots), it_act + bns (India Code timeouts).
**Session 2026-12-09 (learning + fact-form fix):**
- Study guide: `docs/Phase2_Progress_Guide.html` (source) → `.pdf` via headless Edge (`--user-data-dir` temp profile).
  Has: overview, C1 steps, 3A final dataset tables, 3B metrics (precision/recall/F1, macro vs weighted, bootstrap CI,
  imbalance + class weights), full baseline section, C7, C8, tests, quiz, glossary. User says "add it" → append the topic
  just taught. `docs/_guide_new.pdf` = newest render (old PDF was locked open in a viewer; swap it in when closed).
- Taught so far: dataset columns/categories/subs (38 raw subs, 10 dropped = 7 Cyber Attack + 3 Crime Against W&C, all
  synthetic), final 13 cat / 29 subs table, F1 + imbalance, baselines, C7 classification, fact form + regex + eval.
  NOT yet taught in depth: C8 playbooks code. Not yet in the PDF: C7 classification, fact form, regex, fact eval, results.
- Fact-form answer key: `data/i4c_cyberguard/c7/facts_gold.csv` 100/100 filled by CLAUDE = **silver labels**
  (rules: `facts_gold_guidelines.md`; blank backup kept). User must re-check ~20 rows before the paper calls it gold.
- Regex test: `c7/identifiers_gold.json` (25 synthetic complaints with digits) → `identifiers_report.txt`:
  precision 100%, recall 95% (misses "50k" without Rs, and bare numbers by design).
- **Fact-form fix DONE by Claude at user's request (UNCOMMITTED):** `app/services/extract.py` (evidence-word grounding for
  contact_channel / methods / actions_taken / money_lost, generic-platform filter, prompt lines), `scripts/eval_facts.py`
  (platform name normaliser), 4 new tests → 138 pass. llama3.2 on the 100 silver rows, before → after:
  money_lost acc 63→80% (halluc 77→15%), methods P 13→59% F1 20→50%, actions P 5→83% F1 10→63%, platforms F1 59→71%,
  contact_channel acc 46→68% (still 53% halluc), rows with an unsupported fact 98→79%. money_lost true→false = 0 (safe).
  Caveat: rules designed on these same rows → confirm on a FRESH ~50-row val sample. Before-fix files kept (`*_before_fix.*`).
- Research (portal + arXiv 2412.16614 + 2025 I4C stats): portal has 2 sections (Women/Child = CSEAM/RGR, anonymous only
  for RGR/sexually explicit content → re-check CIT-SEX-01; "Other cybercrimes" = category+sub dropdown behind OTP login,
  MHA manual Annexure A link is 404). IIT-K paper: 14 categories, weighted-F1 71.5 (HingRoBERTa), leaky split, LLM augmentation.
  2025: investment scams 77% of losses, sextortion 19% of cases, digital arrest — none has its own NCRP label.
  Proposed (user has NOT decided): add a scam-type label (~1k val/test rows), a human gold subset (~500 test rows,
  kappa), a synthetic test-only set with digits + non-Roman scripts; later train-only augmentation, category-level
  scores vs the paper, officer-feedback loop.

**Built late 2026-12-09 (ALL UNCOMMITTED on `phase2`, not yet taught to the user):**
C6 `app/services/retrieve.py` (BM25 + nomic vector → RRF → optional cross-encoder rerank, `rerank.py`) + `scripts/build_index.py`
(index `data/i4c_cyberguard/index/`: 66,640 TRAIN rows, max 3 per group, no synthetic) + `scripts/eval_retrieval.py`;
C5 `router.py` (rules → LLM fallback) + `eval_sets/router_gold.json` + `scripts/eval_router.py`; C4 `pii.py`; C9-lite `summary.py`
(rule-based priority 1–5, no LLM); `help.py` (BM25 over playbook steps, verbatim + citations); `ocr.py` (EasyOCR);
LangGraph `app/pipeline/graph.py` (sanitize → route → small_talk | help | retrieve → classify → extract → playbook → summarise);
`app/main.py` FastAPI; `frontend/`; `scripts/run_pipeline.py`, `eval_pipeline.py` (29-class e2e, NOT yet run);
`classify.py` now takes retrieval labels as extra shortlist candidates + similar cases as few-shot hints; tests test_api/pipeline/retrieve.
**C5 router results** (100 msgs: 60 synthetic + 40 real VAL): rules only acc 0.92 (small_talk recall 0.53); **rules+LLM acc 0.95**,
72% decided by rules, 0 complaints lost to small_talk/help (3 complaints → scam_check).
**C6 results (2026-12-10, VAL 627 rows, k=4, `c6/retrieval_report.txt`):**
| mode | hit@4 | MRR@4 | kNN macro-F1 | shortlist recall (TF-IDF top5 ∪ case labels) | ms/query (CPU) |
| bm25 | 0.552 | 0.416 | 0.221 | 0.818 | 1 |
| vector | 0.561 | 0.418 | 0.234 | 0.813 | 38 |
| **hybrid** | **0.574** | **0.440** | 0.225 | 0.820 | 26 |
| hybrid_rerank | 0.566 | 0.423 | 0.227 | 0.829 | 1977 |
TF-IDF top-1 on same rows 0.329; TF-IDF top-5 recall 0.791. Verdict: hybrid best; reranker (mmarco MiniLM, trained on
query→passage) does NOT help and is ~75× slower → proposed: `config.RETRIEVE_MODE` default `hybrid_rerank` → `hybrid`
(user has NOT approved the edit yet); keep rerank as a negative ablation row in the paper. kNN vote (0.22) << TF-IDF (0.33):
retrieval helps classification only marginally (+3 pts shortlist recall).
GPU: RTX 3050 Laptop 4 GB exists, but torch is `+cpu` and `rerank.py` hard-codes device="cpu". Kept CPU (Lambda has no GPU,
so CPU latency is the honest number). Set up CUDA torch only if we fine-tune a model (MuRIL/IndicBERT) later.
Only TRAINED model so far = TF-IDF+LogReg; the LLM is prompt-only (no fine-tuning) by design.

**APP ARCHITECTURE CHANGED + BUILT END TO END (2026-12-10, by Claude at the user's request, UNCOMMITTED):**
- Classification = **TF-IDF + LogReg top-1** (test: macro-F1 0.301, weighted-F1 0.476, acc 46.2%; 13-category acc 65.1%).
  The LLM no longer picks the label. `TfidfShortlister.ranked()` gives top-3 probs (shown to the officer).
- Graph: sanitize → route → small_talk | help (RAG #1, BM25 over playbook steps) | **scam** (new) |
  complaint: classify → extract → playbook (lookup, NOT RAG) → similar → summarise.
  `similar` = TRAIN-case retrieval for the officer only, `SIMILAR_CASES=low_confidence` (top prob < 0.40); never changes label.
  `RETRIEVE_MODE` default now `hybrid`.
- Scam check (RAG #2): `app/services/scam.py` = 10 warning-sign regexes + BM25 over `app/data/scam_patterns.json`
  (13 patterns, written by Claude, advice = playbook step ids, digital arrest cites PIB) → verdict + cited steps +
  5 follow-up questions. `POST /api/v1/scam/convert`: no engagement → scam_report saved + Chakshu steps;
  engaged → LLM complaint draft (guard: no invented digits, must state loss; template fallback; suspect ids/time re-added),
  user edits + confirms → `/analyze` with `intent=complaint` (router skipped, route.source="user").
- RAG #3 linked cases: `app/services/cases.py` JSONL store `data/cases/cases.jsonl` (→ DynamoDB later); links by shared
  identifier (phone/UPI/URL/email/account) + BM25 text similarity. `GET /api/v1/cases`, `/cases/{id}/linked`.
- Frontend: `components/ScamCheck.jsx` (verdict → questions → report/draft), victim + cyber dashboards updated
  (TF-IDF top-3 bars, confidence chip, linked cases, scam-report list). 185 tests pass; live flow verified with Ollama.
- Known gaps: pattern texts need review vs official advisories; complaint-branch identifiers miss bare links (bit.ly/x)
  — only scam messages catch them; scam-pattern matching not evaluated on a labelled set; UI not browser-tested by Claude.

**Fine-tuning prep (2026-12-10 afternoon, by Claude; the USER runs the training runs themselves):**
- Learning curve (`scripts/learning_curve.py`, `baselines/learning_curve.txt`): TF-IDF val macro-F1 10/25/50/75/100% =
  0.238/0.278/0.296/0.308/0.317, acc flat ~46% → data volume is not the limit; gains only on rare classes.
- Outside data search (HF + Kaggle via Chrome): nothing usable to map (templated / wrong labels / synthetic / aggregates).
- Augmentation `scripts/augment_rare.py` (Llama paraphrase, train-only, label-consistency source filter, keeps group_id):
  stopped early by user → `augmented/aug_rows.csv` = 325 rows (ransomware 159, defacement 102, damage_tampering 64).
  cyber_terrorism + cyber_trafficking excluded: their rows are mostly loan-app blackmail/sextortion (label noise).
- CUDA torch 2.14.1+cu130 via `[tool.uv.sources]` in pyproject (Windows only). `/models/` gitignored.
- `scripts/finetune.py`: one encoder + 2 heads (29 subs + 13 cats), frozen word embeddings, bf16, grad checkpointing,
  bs 8×4, lr 3e-5 (heads 1e-3), early stop on val sub macro-F1, then TEST once → `models/<name>/test_report.txt`.
  MuRIL could not even overfit 64 rows (mBERT/HingRoBERTa could) → default model = `l3cube-pune/hing-roberta`
  (IIT-K paper's model). Smoke 2k rows: val cat acc 0.66, sub acc 0.43 after 3 epochs. ~6 batch/s → ~25 min/epoch full.
  Full run `models/hing-roberta/`: epoch 1 VAL sub macro-F1 0.298, weighted 0.474, acc 0.479, cat acc 0.673 (mapped 0.680).
  Epoch 2 crashed 4× early (CUDA OOM / CUBLAS errors). Cause found: system RAM exhausted (Notion app held ~12 GB of
  15 GB). Script now: bf16 frozen embeddings (peak 2.0 GB), mid-epoch `last.pt` every 2000 batches, `--resume`,
  watchdog `scripts/train_until_done.ps1` (auto-restart, kills hung process after 5 min). Resume = from best.pt
  (epoch 1 weights, AdamW moments reset, schedule fast-forwarded). AWS beginner guide: `docs/AWS_Guide.pdf`.
  Epoch 2 VAL: sub macro-F1 **0.336** (beats TF-IDF 0.317), weighted 0.498, acc 0.508, cat macro 0.356, cat acc 0.668/0.680.
- USER DECISION (2026-12-10): keep the synthetic Cyber Attack category (comparability with IIT-K, 14 cats) and train
  with augmentation. `scripts/add_cyber_attack.py` → `labeled_v2.csv` + `split_v2.csv` (102,866 rows, 14 cats / 36 subs;
  cyber_attack = 7 subs, stratified RANDOM split since only 5 near-dup groups; v1 rows keep their split; v1 files
  untouched). `finetune.py --data v2` reports test with AND without synthetic rows. Augmentation round 2 adds
  matrimonial_fraud, email_hacking, cryptocurrency (never sexual-content classes). Chain `scripts/after_run1.ps1`
  (running, log `models/after_run1.log`): wait for run 1 test report → augment (~1,570 rows) → run 2
  `models/hing-roberta_v2_aug/`. IIT-K paper: HingRoBERTa 74.41% acc / F1 71.49 (14 cats, leaky split, LLaMA aug).
- RUN 1 TEST (v1, no aug, best=epoch 2): sub macro-F1 0.310, weighted 0.491, acc 50.1%; cat head macro 0.312,
  weighted 0.673, acc 66.7%; catmap acc 67.9%. Zero F1: cyber_terrorism, cyber_trafficking, sexually_explicit_act.
- RAG FUSION step 1 (`scripts/eval_fusion.py`, kNN-LM style p = a*model + (1-a)*kNN vote, tuned on val, test once,
  `models/hing-roberta/fusion/fusion_report.txt`): model+hybrid RAG sub F1 0.313 / acc 51.6% / cat acc 69.5% /
  cat wF1 0.688; model+ftemb RAG 0.314 / 51.1% / 69.0%; ftemb kNN vote ALONE (k=20) cat acc 71.4%, sub acc 52.3%.
  Small but consistent gains. Cite kNN-LM (Khandelwal ICLR 2020), kNN-MT, REINA (ACL 2022) — verify before paper.
- Augmentation: Llama run cancelled; CLAUDE wrote 824 paraphrases (augmented/claude/out_*.tsv, sources src_*.txt),
  built by `scripts/build_aug_claude.py` → `augmented/aug_rows_claude.csv` (Llama rows kept in aug_rows.csv, unused).
  `finetune.py --aug-file`, wrapper `-AugFile`. RUN 2 started 15:30: `train_until_done.ps1 -Aug -Data v2
  -AugFile aug_rows_claude.csv` → `models/hing-roberta_v2_aug/`. after_run1.ps1 is obsolete.
  Next: re-run eval_fusion.py on run 2 (needs v2 index? index is v1 TRAIN only — note), then step 2 RAG (REINA-style).
- IIT-K REPLICA (`scripts/replicate_iitk.py` → `labeled_iitk.csv`, `split_iitk.csv`): hackathon train.csv, dropna +
  exact-row dedup + drop "Report Unlawful Content" = 85,875 rows, all 14 category counts == their Table IV. Val = 20%
  stratified of train (17,175), test = test.csv same cleaning (29,067). Leakage: 10.8% test texts identical to a train
  text (not 17%). label_sub = label_cat (14 classes). `--data iitk` / `-Data iitk` → `models/hing-roberta_iitk/`.
  USER GOAL: beat IIT-K (74.41% acc / F1 71.49) on THEIR protocol, then add RAG. Run 2 STOPPED at end of epoch 1
  (last.pt saved, resume later). RUN 3 (iitk, no aug: our paraphrases come from v1-split rows that may sit in
  their test → leak) started 16:01. Next: eval_fusion on run 3 (needs an index over iitk TRAIN rows).
  Run 3 VAL: epoch 1 acc 73.8% / wF1 0.717 / macro 0.350; epoch 2 acc 73.0% / wF1 0.725 / macro 0.390 (best.pt).
  PAUSED 16:55 by user (went home) after epoch 2; last.pt saved at end of epoch 2 → resume starts epoch 3 cleanly.
  `eval_fusion.py --data iitk --run models/hing-roberta_iitk` ready (in-memory BM25 over iitk TRAIN + ftemb kNN,
  plus [acc-tuned] rows since IIT-K headline = accuracy). Run 2 (v2+aug) paused after epoch 1 (last.pt).
  **RUN 3 DONE (2026-12-10 evening):** 5 epochs, best = epoch 3 (VAL acc 74.1%, wF1 0.732). TEST (29,067, their split):
  acc **74.03%**, wF1 **0.730**, macro 0.398 (real rows only: acc 72.85, wF1 0.718; synthetic cyber_attack = 1.000).
  RAG fusion (`models/hing-roberta_iitk/fusion/fusion_report.txt`): model+BM25 (a=0.6 k=5, VAL-F1 tuned) acc **75.20%**,
  wF1 **0.733**, macro 0.415; acc-tuned 75.48%; ftemb fusion 75.25%. Beats IIT-K 74.41 / 71.49. CAVEAT: 10.8% of their
  test texts are in train, so retrieval can find the exact text → re-score fusion on non-duplicate test rows before claiming.
  Fixes: finetune.py skips is_boilerplate/is_catch_all views if absent; train_until_done.ps1 stale-check counts from attempt start.
  OLD RESUME ORDER: (1) run 3: `powershell -ExecutionPolicy Bypass -File scripts/train_until_done.ps1 -Data iitk`
  (2) eval_fusion on run 3 → compare with IIT-K 74.41/71.49 (3) run 2: `... -Aug -Data v2 -AugFile aug_rows_claude.csv`.

**RAG KNOWLEDGE BASE BUILT (2026-12-10 evening, by Claude at the user's request, UNCOMMITTED):**
- User decision: move from verbatim/lookup answers to REAL RAG = retrieve official text + playbook steps, LLM generates
  the answer (help, scam check, citizen triage, cyber-cell brief) with the retrieved passages as context.
- `knowledge/manifest.json` (36 docs: file, source key, audience all|cyber_cell, download URL, manual flag),
  `knowledge/raw/` (31 downloaded, gitignored), `knowledge/chunks.jsonl` (730 chunks ~180 words, 1-sentence overlap,
  page for PDFs), `knowledge/index/chroma` (gitignored; collections `official_docs` 730 + `playbook_steps` 79, nomic).
- `scripts/build_knowledge.py download|chunks|index|all|search`, `app/services/knowledge.py` (Passage, chunker,
  KnowledgeBase.search(query, collection=docs|steps, audience, labels, sources) hybrid BM25+vector RRF, BM25 fallback),
  `tests/test_knowledge.py` (16). sources.json + `rbi_beaware`, `it_amendment_2008`. `uv` group `knowledge` (pymupdf, bs4).
  config KNOWLEDGE_DIR / KNOWLEDGE_MODE. 201 tests pass.
- MANUAL downloads still needed (sites block scripts; Chrome extension was not connected): npci_udrm, bns, it_act
  (consolidated, India Code), online_gaming_act_2025, rbi_sachet. it_amendment_2008 is an OCR scan (typos).
- NEXT: generation layer (per-output prompts, every sentence cites a passage id, number guard, must-show steps
  e.g. 1930 when money lost, verbatim fallback), wire into graph nodes help/scam/complaint + officer brief, eval
  (faithfulness, citation accuracy, 1930 recall, verbatim vs generated).

**FINAL DESIGN BUILT LOCALLY (2026-12-10 night, by Claude at the user's request, UNCOMMITTED, 210 tests pass):**
- Classifier in the app = `app/services/fusion.py`: run-1 HingRoBERTa (29 subs, matches playbooks) + hybrid vote of 10 TRAIN
  neighbours, a=0.8 (`config.CLASSIFIER=fusion|tfidf`). 75.20% = run 3 (14 IIT-K cats, benchmark only, not in the app).
- Triage = `app/services/triage.py` (`TRIAGE_MODE=rag|rules`): LLM understanding (no fact form; identifiers stay regex) →
  hybrid + cross-encoder rerank over playbook steps (label-filtered) + official docs → LLM writes cited sentences (cite
  field = enum of retrieved ids) → guard (no-cite / invented-number / repeat dropped) + `app/data/safety_rules.json`
  (1930 when money lost, CSAM no-screenshot, sextortion, terror, CC-ALL-01) → fallback verbatim steps.
  Priority = `summary.summarise_understanding`. UI: `frontend/src/components/TriageAnswer.jsx` on both dashboards.
  Local latency ~1.5-2 min/complaint (llama3.2, 3 calls + CPU rerank).
- Ablation A (rules) vs B (RAG) vs C (RAG+safety), metrics step P/R, 1930 recall, uncited actions: TO DO LATER (say "yet to be done").

**TO BUILD NEXT (user decisions 2026-12-10, after the PPT):**
1. Help branch: **LLM-first, RAG only if relevant**: R3 search → reranker score above a threshold → cited answer from
   passages; else plain LLM answer marked "general guidance, not from an official source", number guard on. Tune the
   threshold on ~20 questions. (Today's `help.py` = BM25 verbatim, gave an irrelevant step for "how to change ATM PIN".)
2. Scam check UI: explicit "Were you affected?" Yes → checkboxes → draft → confirm; No → Chakshu report + "file anyway".
3. Label display names in `client.js prettyLabel` (e.g. card_sim_swap → "Card fraud / SIM swap").
4. Priority: validate with officer rankings (Spearman / kappa); maybe +1 for amount above a threshold.
5. Scam check verdict by a LIGHT LLM (Nova Micro on AWS, llama3.2 locally) with evidence: regex red flags + BM25 top-3
   scam patterns → LLM returns verdict (scam / suspicious / not a scam) + matched scam type + 1-line reason in plain words.
   Safety floor in code: 2+ red flags (or OTP/PIN request, payment demand) → never below "suspicious"; LLM failure → the
   current rule verdict. Evaluate later on ~100 labelled messages (scam recall first) vs rules-only.

**PPT v3 BUILT 2026-12-10: `docs/Phase2_Review1_v3.pptx` (17 slides, plain Google-Slides style, Arial, white; generator
`docs/_review1_deck_v3.js`; render check via PowerPoint COM export). All changes below are applied. v2 kept untouched.
The 75.20% benchmark result is NOT on any v3 slide (user: initial results = Phase 1 only).**
**Change list used for v3 (PPT, `docs/Phase2_Review1_v2.pptx` was the old deck):**
Changes collected so far:
- Help questions: "LLM-first; RAG over official sources only when a relevant passage is found (relevance gate)".
- ONE architecture slide only (drop the separate local/pipeline diagram): the AWS cloud architecture with the LangGraph
  flow drawn INSIDE the Lambda box, so the whole path is visible end to end: User (browser) → CloudFront + S3 (React app)
  → Cognito (login: citizen / cyber cell) → API Gateway → Lambda [LangGraph nodes] → Bedrock (LLM + Titan embeddings),
  S3 (classifier model, search indexes, official documents), Textract (screenshot text), DynamoDB (cases, linked cases)
  → officer dashboard. Each external service is connected to the node that uses it.
- Dataset slide = ONE simple slide, only: source (I4C / IndiaAI CyberGuard AI Hackathon 2024, real NCRP complaints,
  Hinglish) · 124,915 raw rows (93.7k train + 31.2k test) · after cleaning (drop empty, exact duplicates, "Report Unlawful
  Content"): 85,875 train (68,700 train + 17,175 val) + 29,067 test · 14 categories · median 52 words · "IIT Kanpur
  (arXiv 2412.16614) used this data for 14-category classification; we followed the same cleaning and split so results
  are directly comparable". Drop the long profiling/cleaning-step/imbalance tables.
- "Initial results" = ONE slide, Phase 1 numbers only (no Phase 2 results on it): left = one example complaint → crime
  type → cited advice (the SBI KYC Rs 25,000 example); right = small table: RAG + LLM classification (Llama 3.2 +
  similar-case retrieval, 627 val complaints): crime category accuracy 60.4%, exact sub-type 35.6% · retrieval of
  similar past cases: hit@4 57.4%, MRR 0.44 · baseline TF-IDF + logistic regression (13,406 test): category accuracy
  65.1%, sub-type accuracy 46.2%, macro-F1 0.30. Never write invented numbers (user asked for ">50" for RAG+LLM: the
  honest >50 number is the 60.4% CATEGORY accuracy, computed 2026-12-10 from val_shortlist_retrieval_hybrid_llama3.2.csv).
- Search methods on the architecture slide: NO separate BM25/vector boxes. Say it only in the two subtitles —
  "Classify crime: fine-tuned model + vote of similar past cases (keyword + meaning search)" and
  "Find official steps: keyword + meaning search, then rerank" — plus S3 labelled "model, search indexes, official
  documents" and Titan labelled "meaning search". Scam check / linking: no subtitle (detail for the scam-check slide).
- Architecture diagrams: node boxes show ONLY a short plain name; only "Classify crime" and "Find official steps" get a
  one-line subtitle. Names (proposed 2026-12-10, user to confirm): Read screenshot · Clean input · Hide personal data ·
  Understand request · Chat reply · Answer question · Scam check · Classify crime (fine-tuned model + vote of similar
  past cases) · Read complaint · Find official steps (hybrid search + rerank over playbooks and official documents) ·
  Write advice · Safety check · Priority score · Similar cases · Save & link cases.
- Scam check: "red flags (rules) + similar known scams (search) are given to a lightweight LLM, which decides scam /
  suspicious / safe and explains why; a safety rule stops it from calling a message with strong red flags safe".

**RESUME HERE (next session, updated 2026-12-10):**
1. Ask: change `RETRIEVE_MODE` default to `hybrid`? (user or Claude edits)
2. Ask: commit everything to `phase2` (Dec 9 fact-form fix + all the new C4/C5/C6/C9/pipeline/API/frontend files)?
3. Next experiments: (a) `eval_retrieval.py --llm --retrieve-mode hybrid` = LLM shortlist WITH retrieval vs 0.195 without
   (the main "does RAG help classification?" ablation, ~627 LLM calls); (b) run `scripts/eval_pipeline.py` (29-class e2e, step 28.5).
4. Teach the user the new Dec 9 code (C6, C5, C4, C9, pipeline) — they have not seen it yet. C8 also not taught.
5. Older open items: scam-type label decision; add taught topics to the PDF; user reviews `c7/facts_review_20.csv`;
   browser-check NPCI / IT Act / BNS links; CIT-SEX-01 anonymity wording; "50k" regex; fresh-sample fact-form check;
   optional: class weights / fine-tuned MuRIL to beat TF-IDF 0.30.
In the paper, report the full C grid from run.log (C chosen on val only).
1. C1 finish: 4 baselines (majority class + TF-IDF/LogReg, macro-F1) · 5 commit
2. Week 1 local: 6 C7 labels+fact form · 7 C8 playbooks · 8 C6 hybrid retrieval (train-only index) · 9 C5 router · 10 C4 PII ·
   11 rebuild LangGraph pipeline · 12 C9 node H · 13 pytest unit/e2e tests · 14 local eval vs baseline
3. Week 2 AWS: 15 budget alarms · 16 C3 provider switch · **17 Docker packaging + deploy**: Dockerfile → test locally → push to ECR →
   Lambda from container image → API Gateway; frontend on S3+CloudFront (not containerised); re-embed index with Titan, store in S3
   (no OpenSearch Serverless: too costly; no ECS/EKS) · 18 C12 DynamoDB · 19 C11 Cognito · 20 C10 Textract · 21 cloud smoke test
4. Week 3: 22 C13 analytics · 23 C14 ablations (incl. LLM-only/no-RAG, BM25 vs vector vs hybrid vs +rerank) · 24 metrics ·
   25 headline Bedrock run + Haiku comparison · 26 error analysis · 27 paper · 28 demo/deck ·
   **28.5 end-to-end output check: one sample complaint per class (all 29), locally and on cloud; each shows the crime type + matching
   playbook steps, EVERY step with its official citation (zero uncited actions); fix gaps before the freeze** · 29 merge to main + tag.
- RAG honesty: retrieval for classification must be proven by ablation; RAG over playbooks/FAQ for help questions is the clear use;
  playbook action lookup by label is a deterministic mapping, not RAG.
- Week 1 local ($0): C1, C8, C5, C7, C6, C4. Week 2: AWS setup.

## Dataset decision (2026-11-30)
- Current dataset is bad: 300,999 rows but only 1,083 unique templated texts; platform/city/keywords/user fields are random;
  Phase 1 Precision@4 = 100% is inflated by duplicates; README wrongly calls it "US CFPB".
- Decision: switch to the **I4C / IndiaAI CyberGuard AI Hackathon (2024)** dataset — real NCRP complaints.
  Columns: `category` (~15), `sub_category` (~35), `crimeaditionalinfo` (free text, Hinglish, messy). ~85–90k rows, heavily imbalanced.
  Download mirror: https://huggingface.co/datasets/Dev523/Crime-Reports-Dataset (community mirror).
  Checked 2026-11-30: tagged apache-2.0 but README is empty (no provenance); train 93.7k + test 31.2k = 124,915 rows,
  15 categories / 35 sub-categories, 56 MB. Apache tag is the uploader's claim — the original data is I4C's, so the tag
  alone doesn't prove permission; cite I4C/IndiaAI as source and confirm with guide. Preview shows: templated
  "FRAUD THROUGH UPI ... PLEASE HOLD REVERSE" rows, empty/one-word texts, null sub_category for sexual-content
  categories, digits stripped, real names/emails in text, and some English LLM-style rows (DoS/Malware classes) that look synthetic.
  Paper using it: arXiv 2412.16614.
- Open items: confirm license/permission with guide (some repos say original data is confidential); profile the data
  (row count, duplicates, empty rows, class balance, PII); use stratified splits + macro-F1; update `eval/taxonomy.py`
  and the C8 playbook category mapping to the new ~35 sub-categories; PII masking (C4) becomes mandatory.
- Optional extra test sets: Indian Cyber Scam PhoneCall Hinglish dataset (HF `ysangam/...`) and UCI SMS Spam Collection
  for the scam-check intent.
- Downloaded 2026-11-30 to `data/i4c_cyberguard/train.csv` (42 MB) and `test.csv` (14 MB) — gitignored via `/data/`.
  Columns: category, sub_category, crimeaditionalinfo (multi-line quoted text — parse with a real CSV parser).
- Profiled 2026-11-30 (old corpus read from chroma.sqlite3 for same metrics):
  OLD: 300,999 rows, 1,083 unique (0.4%), median 19 words, 7 cat / 28 sub, imbalance 60:1 after dedupe, 0% Hinglish.
  NEW: 124,915 rows, 105,088 unique (84%), 103,103 usable (deduped, >=5 words), median 52 words (p90 150),
  16 cat / 38 sub (8,827 null sub = sexual-content cats), imbalance 25,194:1 (several classes with 1–2 rows),
  11.6% Hinglish, 8.9% "PLEASE HOLD REVERSE" bank boilerplate, 7.5% under 5 words, 545 texts with conflicting labels,
  17.4% of test texts also in train (leak → re-split after dedupe). ALL digits stripped (no amounts/phones/UPI IDs)
  and punctuation stripped in real rows. Cyber Attack/Dependent Crimes (4,869 rows) is 100% synthetic LLM text
  (only rows with punctuation) → train-only, never test. Sub-categories are mostly payment-channel based and visibly noisy.
  Verdict: much better fit (scorecard ~68/100 vs ~24/100), real NCRP taxonomy; weak on fact extraction (digits gone).
- Next step: cleaning plan (dedupe, drop <5 words, handle boilerplate, merge tiny classes, synthetic = train-only,
  template-aware re-split, macro-F1) → honest baseline (C1).
