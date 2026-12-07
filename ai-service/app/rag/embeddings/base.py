from typing import Protocol, Sequence, runtime_checkable

import numpy as np
from numpy.typing import NDArray

Vectors = NDArray[np.float32]


@runtime_checkable
class EmbeddingProvider(Protocol):
    """Turns text into fixed-size vectors. Implementations must not log text or secrets.

    ``model_id`` and ``dimension`` are stored with every indexed chunk so vectors
    from different models are never mixed.
    """

    @property
    def model_id(self) -> str: ...

    @property
    def dimension(self) -> int: ...

    def embed_documents(self, texts: Sequence[str]) -> Vectors:
        """Return an array of shape ``(len(texts), dimension)``, L2-normalised rows."""
        ...

    def embed_query(self, text: str) -> Vectors:
        """Return an array of shape ``(dimension,)``, L2-normalised."""
        ...
