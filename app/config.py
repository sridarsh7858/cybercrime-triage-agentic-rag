"""Runtime settings, read from environment variables with local defaults.

C3 (step 16) adds LLM_PROVIDER=bedrock; for now only Ollama is implemented.
"""

from __future__ import annotations

import os

LLM_PROVIDER = os.getenv("LLM_PROVIDER", "ollama")
OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://localhost:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.2")

# Context window for Ollama. The 29-label menu is ~1k tokens, a complaint is
# capped at MAX_COMPLAINT_WORDS, so 4096 leaves plenty of room.
OLLAMA_NUM_CTX = int(os.getenv("OLLAMA_NUM_CTX", "4096"))

# Long complaints are cut to this many words before they reach the LLM
# (p90 of the dataset is ~150 words, so this only trims outliers).
MAX_COMPLAINT_WORDS = int(os.getenv("MAX_COMPLAINT_WORDS", "300"))

# ---- C6 retrieval (hybrid BM25 + vector -> RRF -> rerank) ----
# Index built from TRAIN rows only by scripts/build_index.py.
INDEX_DIR = os.getenv("INDEX_DIR", "data/i4c_cyberguard/index")
EMBED_MODEL = os.getenv("EMBED_MODEL", "nomic-embed-text")
# Multilingual cross-encoder (handles Hinglish), small enough for CPU.
RERANK_MODEL = os.getenv("RERANK_MODEL", "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1")
# hybrid won on VAL (hit@4 0.574, 26 ms); the reranker was worse and ~75x slower.
RETRIEVE_MODE = os.getenv("RETRIEVE_MODE", "hybrid")  # bm25 | vector | hybrid | hybrid_rerank
RETRIEVE_POOL = int(os.getenv("RETRIEVE_POOL", "20"))  # candidates from each retriever
RETRIEVE_K = int(os.getenv("RETRIEVE_K", "4"))         # similar cases kept

# ---- App architecture (2026-12-10) ----
# The label comes from TF-IDF + LogReg (test macro-F1 0.301; every LLM setup was lower).
# Similar TRAIN cases do NOT change the label; they are shown to the officer only:
#   off | low_confidence (only when TF-IDF's top probability < LOW_CONFIDENCE) | always
SIMILAR_CASES = os.getenv("SIMILAR_CASES", "low_confidence")
LOW_CONFIDENCE = float(os.getenv("LOW_CONFIDENCE", "0.40"))
# Live case store (complaints + scam reports) used for linking cases. Local JSONL
# file now; DynamoDB on AWS (C12). Lives under /data/ so it is never committed.
CASES_FILE = os.getenv("CASES_FILE", "data/cases/cases.jsonl")

# ---- Knowledge base for RAG generation (official documents + playbook steps) ----
# knowledge/raw/ = downloaded documents, knowledge/chunks.jsonl = their chunks,
# knowledge/index/ = Chroma vectors. Built by scripts/build_knowledge.py.
KNOWLEDGE_DIR = os.getenv("KNOWLEDGE_DIR", "knowledge")
KNOWLEDGE_MODE = os.getenv("KNOWLEDGE_MODE", "hybrid")  # bm25 | vector | hybrid

# ---- Phase 2 final design (2026-12-10) ----
# Classifier: fine-tuned HingRoBERTa + retrieval vote (app/services/fusion.py);
# tfidf = the old TF-IDF + LogReg top-1 (also the automatic fallback).
CLASSIFIER = os.getenv("CLASSIFIER", "fusion")            # fusion | tfidf
CLASSIFIER_RUN = os.getenv("CLASSIFIER_RUN", "models/hing-roberta")
CLASSIFIER_DEVICE = os.getenv("CLASSIFIER_DEVICE", "auto")  # auto | cpu | cuda
# Triage: rag = LLM understanding -> hybrid + rerank over playbook steps and official
# documents -> LLM writes a cited answer -> safety check (app/services/triage.py).
# rules = the old fact form + rule-based step selection (kept for the ablation).
TRIAGE_MODE = os.getenv("TRIAGE_MODE", "rag")              # rag | rules
TRIAGE_RERANK = os.getenv("TRIAGE_RERANK", "1") == "1"     # cross-encoder rerank in R3
TRIAGE_POOL = int(os.getenv("TRIAGE_POOL", "20"))          # hybrid candidates before rerank
TRIAGE_STEPS = int(os.getenv("TRIAGE_STEPS", "6"))         # playbook steps kept per audience
TRIAGE_DOCS = int(os.getenv("TRIAGE_DOCS", "3"))           # official passages kept per audience
SAFETY_RULES_FILE = os.getenv("SAFETY_RULES_FILE", "app/data/safety_rules.json")
