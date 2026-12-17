"""TF-IDF shortlister: the C1 baseline's top-k labels, used by classify.py.

Design C ("shortlist") lets the LLM choose only among the k labels the TF-IDF
model ranks highest. The same model also serves as the fallback when the LLM
gives no valid answer.

The baseline was saved by scripts/baselines.py as a pickled TfidfLR object,
which can only be unpickled with that script importable. scripts/eval_c7.py
therefore exports the plain scikit-learn parts once to
data/i4c_cyberguard/baselines/tfidf_components.joblib, and this module loads
that file: no dependency on scripts/.
"""

from __future__ import annotations

import re
from pathlib import Path

import joblib
import numpy as np
from scipy.sparse import hstack

DEFAULT_PATH = Path("data/i4c_cyberguard/baselines/tfidf_components.joblib")


def normalise_for_tfidf(text: str) -> str:
    """Match the training text: lowercase, no punctuation and NO digits.

    The I4C texts had every digit stripped upstream, so a live complaint with
    amounts and phone numbers is stripped the same way before scoring.
    """
    text = text.lower()
    text = re.sub(r"\d+", " ", text)
    text = re.sub(r"[^\w\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


class TfidfShortlister:
    def __init__(self, word, char, clf):
        self.word, self.char, self.clf = word, char, clf

    @classmethod
    def load(cls, path: Path = DEFAULT_PATH) -> "TfidfShortlister":
        parts = joblib.load(path)
        return cls(parts["word"], parts["char"], parts["clf"])

    def proba(self, texts: list[str]) -> np.ndarray:
        norm = [normalise_for_tfidf(t) for t in texts]
        X = hstack([self.word.transform(norm), self.char.transform(norm)]).tocsr()
        return self.clf.predict_proba(X)

    def top_k(self, text: str, k: int = 5) -> list[str]:
        p = self.proba([text])[0]
        return [str(self.clf.classes_[i]) for i in np.argsort(-p)[:k]]

    def ranked(self, text: str, k: int = 3) -> list[tuple[str, float]]:
        """Top-k (label, probability). The app's classifier: label = ranked(text)[0][0]."""
        p = self.proba([text])[0]
        return [(str(self.clf.classes_[i]), float(p[i])) for i in np.argsort(-p)[:k]]

    def __call__(self, text: str, k: int = 5) -> list[str]:
        return self.top_k(text, k)
