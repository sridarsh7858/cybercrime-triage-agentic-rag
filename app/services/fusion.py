"""Crime-type classifier used by the app: fine-tuned HingRoBERTa + retrieval vote.

    p_final = a * p_model + (1 - a) * p_vote          (late fusion, kNN-LM style)

p_model  softmax of the sub-type head of the model trained by scripts/finetune.py
         (models/hing-roberta = our clean 29-label split, the labels the playbooks use).
p_vote   label vote of the k most similar TRAIN complaints, found by the app's hybrid
         retriever (BM25 + nomic vectors, RRF); each neighbour votes with its RRF score.

a and k are read from models/<run>/fusion/fusion_results.json (tuned on VAL by
scripts/eval_fusion.py; run 1: a=0.8, k=10). Test: sub acc 51.6%, cat acc 69.5%.

The neighbours are kept: the officer sees them as "similar past cases".
If the model files are missing, TfidfShortlister is the fallback (config.CLASSIFIER).
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np

from app import config


def normalise(text: str) -> str:
    """Same text the model was trained on: lowercase, no punctuation, NO digits
    (the I4C rows have every digit stripped, so digits would be unseen tokens)."""
    text = re.sub(r"[^\w\s]", " ", (text or "").lower())
    text = re.sub(r"\d+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


class _TwoHead:
    """Builds the same module as scripts/finetune.py TwoHeadClassifier (state_dict compatible)."""

    @staticmethod
    def build(name: str, n_sub: int, n_cat: int):
        from torch import nn
        from transformers import AutoConfig, AutoModel

        class TwoHeadClassifier(nn.Module):
            def __init__(self):
                super().__init__()
                # from_config: no weight download, best.pt holds every weight
                self.encoder = AutoModel.from_config(AutoConfig.from_pretrained(name))
                hidden = self.encoder.config.hidden_size
                self.drop = nn.Dropout(0.1)
                self.sub_head = nn.Linear(hidden, n_sub)
                self.cat_head = nn.Linear(hidden, n_cat)

            def forward(self, input_ids, attention_mask):
                out = self.encoder(input_ids=input_ids, attention_mask=attention_mask)
                cls = self.drop(out.last_hidden_state[:, 0])
                return self.sub_head(cls), self.cat_head(cls)

        return TwoHeadClassifier()


class FusionClassifier:
    source = "hingroberta+rag"

    def __init__(self, run_dir: str | Path | None = None, *, retriever=None, device: str | None = None):
        import torch
        from transformers import AutoTokenizer

        self.dir = Path(run_dir or config.CLASSIFIER_RUN)
        meta = json.loads((self.dir / "labels.json").read_text(encoding="utf-8"))
        self.subs: list[str] = meta["subs"]
        self.cats: list[str] = meta["cats"]
        dev = device or config.CLASSIFIER_DEVICE
        self.device = ("cuda" if torch.cuda.is_available() else "cpu") if dev == "auto" else dev
        self.tok = AutoTokenizer.from_pretrained(self.dir / "tokenizer")
        self.model = _TwoHead.build(meta["model"], len(self.subs), len(self.cats))
        state = torch.load(self.dir / "best.pt", map_location="cpu")
        self.model.load_state_dict(state)
        self.model.float().to(self.device).eval()
        self.alpha, self.k = self._fusion_cfg()
        self._retriever = retriever
        self.max_len = 256

    def _fusion_cfg(self) -> tuple[float, int]:
        path = self.dir / "fusion" / "fusion_results.json"
        if path.exists():
            for row in json.loads(path.read_text(encoding="utf-8")):
                if row["system"].startswith("model + RAG (hybrid)"):
                    return float(row["sub_cfg"]["alpha"]), int(row["sub_cfg"]["k"])
        return 0.8, 10

    @property
    def retriever(self):
        if self._retriever is None:
            from app.services import retrieve
            self._retriever = retrieve.default()
        return self._retriever

    def model_probs(self, text: str) -> np.ndarray:
        import torch
        enc = self.tok(normalise(text) or "empty", truncation=True, max_length=self.max_len,
                       return_tensors="pt").to(self.device)
        with torch.no_grad():
            ls, _ = self.model(enc["input_ids"], enc["attention_mask"])
        return torch.softmax(ls.float(), -1)[0].cpu().numpy()

    def neighbours(self, text: str):
        """The k most similar TRAIN complaints (hybrid, no rerank). [] if retrieval fails."""
        try:
            return self.retriever.search(text, k=self.k, mode="hybrid")
        except Exception:  # noqa: BLE001 - Ollama down etc.: the model still answers
            return []

    def classify(self, text: str, top: int = 3) -> dict:
        p_model = self.model_probs(text)
        hits = self.neighbours(text)
        ix = {l: i for i, l in enumerate(self.subs)}
        p_vote = np.zeros(len(self.subs), dtype=np.float32)
        for h in hits:
            if h.label in ix:
                p_vote[ix[h.label]] += h.rrf_score or 1.0
        if p_vote.sum() > 0:
            p = self.alpha * p_model + (1 - self.alpha) * p_vote / p_vote.sum()
            source = self.source
        else:
            p, source = p_model, "hingroberta"
        order = np.argsort(-p)[:top]
        return {"ranked": [(self.subs[i], float(p[i])) for i in order],
                "model_top": self.subs[int(p_model.argmax())],
                "vote_top": self.subs[int(p_vote.argmax())] if p_vote.sum() > 0 else None,
                "alpha": self.alpha, "k": self.k, "hits": hits, "source": source}

    def ranked(self, text: str, k: int = 3) -> list[tuple[str, float]]:
        return self.classify(text, k)["ranked"]


def load_default():
    """config.CLASSIFIER = fusion (default) | tfidf. Falls back to TF-IDF if the run is missing."""
    if config.CLASSIFIER == "fusion" and (Path(config.CLASSIFIER_RUN) / "best.pt").exists():
        return FusionClassifier()
    from app.services.shortlist import TfidfShortlister
    return TfidfShortlister.load()
