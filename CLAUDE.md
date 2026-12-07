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
**RESUME HERE (2026-12-07): NO new development until the user has learned C7 + C8.** At session start, remind the user:
1. Browser-check 3 links: NPCI UPI dispute page (403 to bots), IT Act + BNS PDFs on India Code (timed out).
2. Read every playbook step (`python scripts/playbook_report.py show <label> --money yes`), start with financial_fraud/upi.
3. Confirm on cybercrime.gov.in the "Report Women/Child Related Crime" section + anonymous option (CIT-SEX-01 wording).
Then help the user learn what was built (C7 classify/shortlist/extract/identifiers, C8 schema/selector/JSON/tests):
explain, quiz, walk through code. Only after that: step 8 C6 hybrid retrieval (BM25 + vector → RRF → rerank, TRAIN-only index).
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
