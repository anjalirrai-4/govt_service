"""Embedding providers following intfloat/multilingual-e5-small conventions."""

from __future__ import annotations

import hashlib
import math
import re
import threading
from functools import lru_cache
from typing import Any, Protocol

from app.config import Settings


class Embedder(Protocol):
    """Protocol for query and passage embedding."""

    def embed_passages(self, texts: list[str]) -> list[list[float]]:
        """Embed document passages with required model prefix."""
        ...

    def embed_query(self, text: str) -> list[float]:
        """Embed a search query with required model prefix."""
        ...


class E5Embedder:
    """Sentence-transformers embedder for intfloat/multilingual-e5-small."""

    def __init__(self, model_name: str = "intfloat/multilingual-e5-small") -> None:
        self.model_name = model_name
        self._model: Any = None
        self._lock = threading.Lock()

    def _get_model(self) -> Any:
        if self._model is None:
            with self._lock:
                if self._model is None:
                    from sentence_transformers import SentenceTransformer

                    try:
                        self._model = SentenceTransformer(
                            self.model_name,
                            device="cpu",
                            local_files_only=True,
                            model_kwargs={"low_cpu_mem_usage": False},
                        )
                    except Exception:  # noqa: BLE001
                        self._model = SentenceTransformer(
                            self.model_name,
                            device="cpu",
                            model_kwargs={"low_cpu_mem_usage": False},
                        )
        return self._model

    def embed_passages(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        prefixed = [f"passage: {t}" for t in texts]
        vectors = self._get_model().encode(prefixed, normalize_embeddings=True)
        return [[float(x) for x in vec] for vec in vectors]

    def embed_query(self, text: str) -> list[float]:
        prefixed = f"query: {text}"
        vec = self._get_model().encode(prefixed, normalize_embeddings=True)
        return [float(x) for x in vec]


_TOKEN_RE = re.compile(r"[\w\u0C80-\u0CFF]+", re.UNICODE)
_STOPWORDS = frozenset(
    {
        "the",
        "a",
        "an",
        "for",
        "of",
        "to",
        "in",
        "is",
        "and",
        "or",
        "with",
        "on",
        "at",
        "by",
        "from",
        "this",
        "that",
        "what",
        "how",
        "i",
        "my",
        "need",
        "want",
    }
)


_CONCEPT_CLUSTERS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("concept:birth", ("birth", "born", "child", "baby", "hospital", "ಜನನ")),
    ("concept:death", ("death", "deceased", "cremation", "burial", "ಮರಣ")),
    ("concept:trade", ("trade", "licence", "license", "shop", "business", "ವ್ಯಾಪಾರ")),
    ("concept:property", ("property", "tax", "khata", "assessment", "ಆಸ್ತಿ", "ತೆರಿಗೆ")),
    ("concept:docs", ("document", "documents", "proof", "identity", "card", "copy", "ದಾಖಲೆ")),
    ("concept:fees", ("fee", "fees", "cost", "charge", "amount", "rs", "ಶುಲ್ಕ")),
    ("concept:proc", ("procedure", "process", "step", "steps", "apply", "counter", "ವಿಧಾನ")),
    ("concept:forms", ("form", "forms", "link", "portal", "http", "https", "ಫಾರ್ಮ್")),
    ("concept:dept", ("department", "division", "office", "contact", "ಇಲಾಖೆ")),
)


class FakeEmbedder:
    """Deterministic unit-normalized embedder modeling semantic overlap for offline tests."""

    def __init__(self, dim: int = 512) -> None:
        self.dim = dim

    def _add_feature(self, vec: list[float], feat: str, weight: float) -> None:
        digest = hashlib.sha256(feat.encode("utf-8")).digest()
        idx = int.from_bytes(digest[:4], "big") % self.dim
        sign = 1.0 if (digest[4] & 1) == 0 else -1.0
        vec[idx] += weight * sign

    def _embed(self, text: str) -> list[float]:
        vec = [0.0] * self.dim
        raw_tokens = _TOKEN_RE.findall(text.lower())
        tokens = [t for t in raw_tokens if t not in _STOPWORDS] or raw_tokens
        if not tokens:
            vec[0] = 1.0
            return vec

        tok_set = set(tokens)
        for tok in tok_set:
            self._add_feature(vec, f"w:{tok}", 1.5)
            if len(tok) >= 4:
                for i in range(len(tok) - 3):
                    self._add_feature(vec, f"g:{tok[i : i + 4]}", 0.2)

        lowered = text.lower()
        for concept, cues in _CONCEPT_CLUSTERS:
            if any(
                tok.startswith(c) or (not c.isascii() and c in lowered)
                for tok in tok_set
                for c in cues
            ):
                self._add_feature(vec, concept, 3.0)

        norm = math.sqrt(sum(v * v for v in vec))
        if norm == 0.0:
            vec[0] = 1.0
            return vec
        return [v / norm for v in vec]

    def embed_passages(self, texts: list[str]) -> list[list[float]]:
        return [self._embed(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._embed(text)


@lru_cache(maxsize=4)
def _cached_e5(model_name: str) -> E5Embedder:
    return E5Embedder(model_name=model_name)


def get_embedder(settings: Settings) -> Embedder:
    """Return configured Embedder implementation."""
    if settings.embed_provider == "fake":
        return FakeEmbedder()
    return _cached_e5(settings.embed_model)
