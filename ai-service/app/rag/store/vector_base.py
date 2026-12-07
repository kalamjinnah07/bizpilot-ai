from dataclasses import dataclass
from typing import Protocol, Sequence

from numpy.typing import NDArray
import numpy as np

from app.rag.access import Principal


@dataclass(frozen=True)
class ChunkKey:
    """Identifies a chunk independently of any storage engine's internal ids."""

    document_id: str
    chunk_index: int


@dataclass(frozen=True)
class VectorHit:
    key: ChunkKey
    score: float  # cosine similarity in [-1, 1]


class IncompatibleEmbeddingError(Exception):
    """The embedding model or dimension differs from the one the index was built with."""


class VectorStore(Protocol):
    """Storage and exact nearest-neighbour search for chunk embeddings.

    Implementations must lock the index to a single embedding model and dimension and
    refuse to mix vectors, and must apply the principal's access filter inside the query.
    """

    def ensure_compatible(self, model_id: str, dimension: int) -> None:
        """Lock the index to this model on first use; raise IncompatibleEmbeddingError on a mismatch."""
        ...

    def upsert(
        self,
        document_id: str,
        chunk_indexes: Sequence[int],
        vectors: NDArray[np.float32],
        *,
        model_id: str,
    ) -> None:
        """Insert or replace the vectors of a document's chunks (idempotent)."""
        ...

    def delete_document(self, document_id: str) -> None: ...

    def search(
        self,
        query_vector: NDArray[np.float32],
        *,
        principal: Principal,
        model_id: str,
        top_k: int,
        min_score: float,
    ) -> list[VectorHit]:
        """Best cosine matches with score >= min_score, best first. Empty if nothing is indexed."""
        ...

    def count(self) -> int: ...
