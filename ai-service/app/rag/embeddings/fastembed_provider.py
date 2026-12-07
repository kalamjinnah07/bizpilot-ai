import logging
import subprocess
import sys
from pathlib import Path
from typing import Callable, Sequence

import numpy as np

from app.rag.embeddings.base import Vectors
from app.rag.embeddings.errors import EmbeddingProviderUnavailable

logger = logging.getLogger(__name__)

DEFAULT_MODEL = "BAAI/bge-small-en-v1.5"  # 384 dimensions, about 67 MB quantised ONNX, English
_PROBE_TIMEOUT_SECONDS = 60
_probe_result: str | None = None  # None = not probed yet, "" = healthy, otherwise a reason


def probe_onnxruntime() -> str:
    """Return "" if onnxruntime imports cleanly in a child process, otherwise a short reason.

    onnxruntime is a native library; on an incompatible machine importing it can crash
    the whole interpreter (segmentation fault). Probing in a subprocess keeps such a
    crash from taking the API service down.
    """
    global _probe_result
    if _probe_result is not None:
        return _probe_result
    try:
        completed = subprocess.run(
            [sys.executable, "-c", "import onnxruntime"],
            capture_output=True,
            timeout=_PROBE_TIMEOUT_SECONDS,
            check=False,
        )
        _probe_result = "" if completed.returncode == 0 else f"the onnxruntime package is missing or failed to load (exit code {completed.returncode})"
    except (OSError, subprocess.TimeoutExpired) as error:
        _probe_result = f"the onnxruntime runtime could not be checked ({type(error).__name__})"
    return _probe_result


class FastEmbedProvider:
    """Local embeddings through FastEmbed (ONNX). No API key, no network after the model is cached.

    The model is downloaded once from the Hugging Face hub into ``cache_dir`` and only when
    ``allow_download`` is true; otherwise only already-cached files are used.
    """

    def __init__(
        self,
        model_name: str = DEFAULT_MODEL,
        cache_dir: Path | str | None = None,
        *,
        allow_download: bool = False,
        batch_size: int = 32,
        probe: Callable[[], str] = probe_onnxruntime,
        loader: Callable[..., object] | None = None,
    ) -> None:
        reason = probe()
        if reason:
            raise EmbeddingProviderUnavailable(f"FastEmbed is unavailable: {reason}.")
        self._model_name = model_name
        self._cache_dir = str(cache_dir) if cache_dir else None
        self._allow_download = allow_download
        self._batch_size = batch_size
        self._model: object | None = None
        self._text_embedding_cls = loader if loader is not None else self._import_text_embedding()
        self._dimension = self._lookup_dimension()

    @staticmethod
    def _import_text_embedding() -> Callable[..., object]:
        try:
            from fastembed import TextEmbedding
        except Exception as error:  # ImportError or a failure inside the native libraries
            raise EmbeddingProviderUnavailable(
                f"FastEmbed could not be imported ({type(error).__name__})."
            ) from None
        return TextEmbedding

    def _lookup_dimension(self) -> int:
        lister = getattr(self._text_embedding_cls, "list_supported_models", None)
        if lister is None:
            raise EmbeddingProviderUnavailable("FastEmbed does not report its supported models.")
        for description in lister():
            if description.get("model") == self._model_name:
                return int(description["dim"])
        raise EmbeddingProviderUnavailable(f"FastEmbed does not support the model '{self._model_name}'.")

    @property
    def model_id(self) -> str:
        return f"fastembed:{self._model_name}"

    @property
    def dimension(self) -> int:
        return self._dimension

    def _ensure_model(self) -> object:
        if self._model is None:
            try:
                self._model = self._text_embedding_cls(
                    model_name=self._model_name,
                    cache_dir=self._cache_dir,
                    local_files_only=not self._allow_download,
                )
            except Exception as error:
                logger.error("FastEmbed model load failed (%s)", type(error).__name__)
                raise EmbeddingProviderUnavailable(
                    "The embedding model is not available locally. Set RAG_ALLOW_MODEL_DOWNLOAD=true "
                    "once to download it, or check the model cache directory."
                ) from None
        return self._model

    def _finish(self, rows: list, expected: int) -> Vectors:
        matrix = np.asarray(rows, dtype=np.float32).reshape(expected, -1) if expected else np.zeros((0, self._dimension), np.float32)
        if matrix.shape != (expected, self._dimension):
            raise EmbeddingProviderUnavailable("The embedding model returned an unexpected vector size.")
        norms = np.linalg.norm(matrix, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        return (matrix / norms).astype(np.float32)

    def embed_documents(self, texts: Sequence[str]) -> Vectors:
        if not texts:
            return np.zeros((0, self._dimension), dtype=np.float32)
        model = self._ensure_model()
        rows = list(model.passage_embed(list(texts), batch_size=self._batch_size))  # type: ignore[attr-defined]
        return self._finish(rows, len(texts))

    def embed_query(self, text: str) -> Vectors:
        model = self._ensure_model()
        rows = list(model.query_embed(text))  # type: ignore[attr-defined]
        return self._finish(rows[:1], 1)[0]
