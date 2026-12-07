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
