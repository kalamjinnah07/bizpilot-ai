import hashlib
import os
import re
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Awaitable, Callable

from app.rag.ingestion.errors import DocumentRejected
from app.rag.ingestion.validators import PDF_MAGIC, has_pdf_magic

CHUNK_SIZE = 64 * 1024
Reader = Callable[[int], Awaitable[bytes]]
_STORAGE_NAME = re.compile(r"[0-9a-f]{32}\.pdf")


@dataclass(frozen=True)
class StagedFile:
    document_id: str
    temp_path: Path
    final_path: Path
    size_bytes: int
    sha256: str


class UploadStorage:
    """Stores uploads under ``<data_dir>/uploads`` using server-generated UUID names only."""

    def __init__(self, uploads_dir: Path) -> None:
        self.uploads_dir = uploads_dir.resolve()
        self.uploads_dir.mkdir(parents=True, exist_ok=True)

    def _path_for(self, name: str) -> Path:
        path = self.uploads_dir / name
        if path.resolve().parent != self.uploads_dir:
            raise RuntimeError("Storage path escaped the uploads directory.")
        return path

    def existing_path(self, storage_name: str) -> Path:
        """Resolve a stored file by its server-generated name. Raises FileNotFoundError if unavailable."""
        if not _STORAGE_NAME.fullmatch(storage_name):
            raise FileNotFoundError
        path = self._path_for(storage_name)
        if not path.is_file():
            raise FileNotFoundError
        return path

    async def stage(self, read: Reader, max_bytes: int) -> StagedFile:
        """Stream the upload to a temp file, enforcing the size limit while reading.

        Memory use is bounded by CHUNK_SIZE. The temp file is removed on any failure.
        """
        document_id = uuid.uuid4().hex
        temp_path = self._path_for(f".{document_id}.part")
        final_path = self._path_for(f"{document_id}.pdf")
        digest = hashlib.sha256()
        total = 0
        try:
            with temp_path.open("xb") as handle:
                while True:
                    chunk = await read(CHUNK_SIZE)
                    if not chunk:
                        break
                    if total == 0 and not has_pdf_magic(chunk[: len(PDF_MAGIC)]):
                        # Reject on the first bytes; a short first chunk is judged below.
                        if len(chunk) >= len(PDF_MAGIC) or not PDF_MAGIC.startswith(chunk):
                            raise DocumentRejected("unsupported_type")
                    total += len(chunk)
                    if total > max_bytes:
                        raise DocumentRejected("too_large")
                    digest.update(chunk)
                    handle.write(chunk)
            if total == 0:
                raise DocumentRejected("empty_file")
            with temp_path.open("rb") as handle:
                if not has_pdf_magic(handle.read(len(PDF_MAGIC))):
                    raise DocumentRejected("unsupported_type")
        except BaseException:
            self.discard(temp_path)
            raise
        return StagedFile(document_id, temp_path, final_path, total, digest.hexdigest())

    def commit(self, staged: StagedFile) -> None:
        os.replace(staged.temp_path, staged.final_path)

    @staticmethod
    def discard(path: Path) -> None:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass
