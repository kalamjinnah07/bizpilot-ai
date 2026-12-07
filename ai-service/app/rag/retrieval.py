from dataclasses import dataclass
from typing import Sequence

from app.rag.access import Principal
from app.rag.embeddings.base import EmbeddingProvider
from app.rag.store.sqlite_index import SqliteChunkIndex
from app.rag.store.vector_base import ChunkKey, VectorStore

MAX_CANDIDATES = 200
DEFAULT_RRF_K = 60


def reciprocal_rank_fusion(
    rankings: Sequence[Sequence[ChunkKey]],
    *,
    k: int = DEFAULT_RRF_K,
) -> list[tuple[ChunkKey, float]]:
    """Merge several best-first rankings: score(item) = sum over rankings of 1 / (k + rank), rank from 1.

    Ties are broken by the best single rank, then by document id and chunk index, so the
    order is fully deterministic.
    """
    if k < 1:
        raise ValueError("k must be at least 1.")
    scores: dict[ChunkKey, float] = {}
    best_rank: dict[ChunkKey, int] = {}
    for ranking in rankings:
        seen: set[ChunkKey] = set()
        for rank, key in enumerate(ranking, start=1):
            if key in seen:  # a repeated item in one ranking counts once, at its best position
                continue
            seen.add(key)
            scores[key] = scores.get(key, 0.0) + 1.0 / (k + rank)
            best_rank[key] = min(rank, best_rank.get(key, rank))
    ordered = sorted(scores, key=lambda key: (-scores[key], best_rank[key], key.document_id, key.chunk_index))
    return [(key, scores[key]) for key in ordered]


@dataclass(frozen=True)
class SearchResult:
    document_id: str
    document_name: str
    page_number: int  # one-based
    chunk_index: int
    start_offset: int
    end_offset: int
    text: str
    score: float  # reciprocal-rank-fusion score; only meaningful for ordering
    vector_score: float | None  # cosine similarity, None if the chunk was not a vector candidate
    keyword_score: float | None  # BM25 relevance (larger is better), None if no keyword match
    vector_rank: int | None
    keyword_rank: int | None


class HybridRetriever:
    """Keyword (FTS5/BM25) + vector (exact cosine) retrieval merged with reciprocal rank fusion.

    ``min_score`` is a cosine floor applied to vector candidates before fusion. Keyword
    candidates are not filtered by it because they already require real term matches.
    """

    def __init__(
        self,
        index: SqliteChunkIndex,
        vector_store: VectorStore,
        embedder: EmbeddingProvider,
        *,
        top_k: int = 5,
        min_score: float = 0.1,
        rrf_k: int = DEFAULT_RRF_K,
    ) -> None:
        self._index = index
        self._vectors = vector_store
        self._embedder = embedder
        self._top_k = top_k
        self._min_score = min_score
        self._rrf_k = rrf_k

    def search(
        self,
        query: str,
        principal: Principal,
        *,
        top_k: int | None = None,
        min_score: float | None = None,
    ) -> list[SearchResult]:
        query = query.strip()
        top_k = self._top_k if top_k is None else top_k
        min_score = self._min_score if min_score is None else min_score
        if not query or top_k < 1:
            return []
        pool = min(max(top_k * 4, 20), MAX_CANDIDATES)

        keyword_hits = self._index.keyword_search(query, principal, pool)
        vector_hits = self._vectors.search(
            self._embedder.embed_query(query),
            principal=principal,
            model_id=self._embedder.model_id,
            top_k=pool,
            min_score=min_score,
        )
        keyword_info = {hit.key: (rank, hit.score) for rank, hit in enumerate(keyword_hits, start=1)}
        vector_info = {hit.key: (rank, hit.score) for rank, hit in enumerate(vector_hits, start=1)}

        fused = reciprocal_rank_fusion(
            [[hit.key for hit in keyword_hits], [hit.key for hit in vector_hits]], k=self._rrf_k
        )
        details = self._index.fetch_chunks([key for key, _ in fused], principal)

        results: list[SearchResult] = []
        for key, score in fused:
            chunk = details.get(key)
            if chunk is None:  # deleted, not indexed, or outside the principal's scope
                continue
            keyword_rank, keyword_score = keyword_info.get(key, (None, None))
            vector_rank, vector_score = vector_info.get(key, (None, None))
            results.append(
                SearchResult(
                    document_id=key.document_id,
                    document_name=chunk.document_name,
                    page_number=chunk.page_number,
                    chunk_index=key.chunk_index,
                    start_offset=chunk.start_offset,
                    end_offset=chunk.end_offset,
                    text=chunk.text,
                    score=score,
                    vector_score=vector_score,
                    keyword_score=keyword_score,
                    vector_rank=vector_rank,
                    keyword_rank=keyword_rank,
                )
            )
            if len(results) >= top_k:
                break
        return results
