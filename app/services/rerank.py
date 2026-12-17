"""Cross-encoder reranker for C6.

A cross-encoder reads the query and one candidate together and outputs a
relevance score. It is far more accurate than comparing two embeddings, but it
must run once per pair, so it only re-orders the few dozen fused candidates.

Default model: cross-encoder/mmarco-mMiniLMv2-L12-H384-v1, a multilingual
MiniLM trained on mMARCO (machine-translated MS MARCO, 14 languages). 118M
parameters, so ~20-30 pairs run in well under a second on CPU. It was trained on
query -> passage relevance, not complaint -> complaint similarity; whether it
helps here is decided by the ablation, not assumed.
"""

from __future__ import annotations

from app import config


class CrossEncoderReranker:
    def __init__(self, model: str | None = None, max_length: int = 256):
        from sentence_transformers import CrossEncoder  # heavy import, lazy

        self.model = CrossEncoder(model or config.RERANK_MODEL, max_length=max_length,
                                  device="cpu")

    def __call__(self, query: str, docs: list[str]) -> list[float]:
        if not docs:
            return []
        return [float(s) for s in self.model.predict([(query, d) for d in docs],
                                                     show_progress_bar=False)]
