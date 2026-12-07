import hashlib
import re
from typing import Sequence

import numpy as np

from app.rag.embeddings.base import Vectors

_TOKEN = re.compile(r"\w+", re.UNICODE)
MIN_DIMENSION = 8
MAX_DIMENSION = 4096


class HashEmbeddingProvider:
    """Deterministic, offline bag-of-words embedder using the hashing trick.

    Texts that share words get similar vectors, so retrieval tests are
    predictable. It needs no network, API key or model download. It is for
    tests and demos, not for production-quality semantic search.
    Uses blake2b, not ``hash()``, so results are identical across runs.
    """

    def __init__(self, dimension: int = 256) -> None:
        if not MIN_DIMENSION <= dimension <= MAX_DIMENSION:
            raise ValueError(f"dimension must be between {MIN_DIMENSION} and {MAX_DIMENSION}.")
        self._dimension = dimension

    @property
    def model_id(self) -> str:
        return f"hash-v1-{self._dimension}"

    @property
    def dimension(self) -> int:
        return self._dimension

    def _embed(self, text: str) -> Vectors:
        vector = np.zeros(self._dimension, dtype=np.float32)
        for token in _TOKEN.findall(text.lower()):
            digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
            value = int.from_bytes(digest, "big")
            sign = 1.0 if (value >> 63) == 0 else -1.0
            vector[value % self._dimension] += sign
        norm = float(np.linalg.norm(vector))
        if norm > 0.0:
            vector /= norm
        return vector

    def embed_documents(self, texts: Sequence[str]) -> Vectors:
        if not texts:
            return np.zeros((0, self._dimension), dtype=np.float32)
        return np.stack([self._embed(text) for text in texts])

    def embed_query(self, text: str) -> Vectors:
        return self._embed(text)
