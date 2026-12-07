from typing import Literal

from pydantic import BaseModel


class DocumentResponse(BaseModel):
    document_id: str
    filename: str
    size_bytes: int
    page_count: int
    sha256: str
    status: Literal["uploaded"]
    workspace_id: str
    created_at: str
