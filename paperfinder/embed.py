"""§8: L2-normalised embeddings, raw cosine clipped at 0."""
from __future__ import annotations

import logging
import math
from collections import Counter
from typing import Protocol

import numpy as np

from . import text

log = logging.getLogger(__name__)


class Embedder(Protocol):
    name: str  # "model2vec" | "tfidf"; selects the noise floor
    def encode(self, texts: list[str]) -> np.ndarray: ...


def _l2_normalize(mat: np.ndarray) -> np.ndarray:
    arr = np.asarray(mat, dtype=np.float32)
    if arr.ndim == 1:
        arr = arr.reshape(1, -1)
    norms = np.linalg.norm(arr, axis=1, keepdims=True)
    safe = np.where(norms > 1e-12, norms, 1.0)
    return arr / safe


def cosine_to_query(query_vec: np.ndarray, doc_vecs: np.ndarray) -> np.ndarray:
    """Raw cosine clipped at 0; vectors are assumed L2-normalised (§8)."""
    if doc_vecs.size == 0:
        return np.zeros((0,), dtype=np.float32)
    q = np.asarray(query_vec, dtype=np.float32).reshape(-1)
    dots = np.asarray(doc_vecs, dtype=np.float32) @ q
    return np.clip(dots, 0.0, 1.0)


class Model2VecEmbedder:
    name = "model2vec"  # minishlab/potion-base-8M, imported lazily

    def __init__(self, model_name: str = "minishlab/potion-base-8M"):
        self.model_name = model_name
        self._model = None

    def _load(self):
        if self._model is None:
            from model2vec import StaticModel  # lazy import (§8)
            self._model = StaticModel.from_pretrained(self.model_name)
        return self._model

    def encode(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, 0), dtype=np.float32)
        model = self._load()
        vecs = model.encode(texts)
        return _l2_normalize(vecs)


class TfidfEmbedder:
    name = "tfidf"  # NumPy fallback built over the candidate pool (§8)

    def _tokenize(self, s: str) -> list[str]:
        toks = [text.stem(t) for t in text.tokenize(text.clean(s))
                if len(t) >= 2 and t not in text.STOPWORDS]
        return toks

    def encode(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, 0), dtype=np.float32)
        docs = [self._tokenize(t) for t in texts]
        vocab: dict[str, int] = {}
        df: Counter[str] = Counter()
        for doc in docs:
            for term in sorted(set(doc)):
                if term not in vocab:
                    vocab[term] = len(vocab)
                df[term] += 1

        n_docs = len(docs)
        n_vocab = len(vocab)
        if n_vocab == 0:
            return np.zeros((n_docs, 1), dtype=np.float32)

        idf = np.empty(n_vocab, dtype=np.float32)
        for term, idx in vocab.items():
            idf[idx] = math.log((1.0 + n_docs) / (1.0 + df[term])) + 1.0

        mat = np.zeros((n_docs, n_vocab), dtype=np.float32)
        for row, doc in enumerate(docs):
            tf = Counter(doc)
            for term, count in tf.items():
                col = vocab[term]
                mat[row, col] = (1.0 + math.log(count)) * idf[col]
        return _l2_normalize(mat)


def get_embedder(preference: str = "auto") -> Embedder:
    """Return requested embedder; 'auto' prefers model2vec and degrades to tfidf."""
    pref = (preference or "auto").lower()
    if pref == "tfidf":
        return TfidfEmbedder()
    if pref == "model2vec":
        emb = Model2VecEmbedder()
        emb._load()  # fail eagerly if explicitly requested
        return emb
    try:
        emb = Model2VecEmbedder()
        emb._load()
        return emb
    except Exception as e:
        log.warning("model2vec unavailable (%s); falling back to tfidf", e)
        return TfidfEmbedder()
