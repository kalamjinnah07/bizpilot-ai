from dataclasses import dataclass

# code -> (HTTP status, safe public message). Messages never contain file content,
# paths, filenames or library exception text.
REJECTIONS: dict[str, tuple[int, str]] = {
    "unsupported_type": (415, "Only PDF files are accepted."),
    "empty_file": (422, "The uploaded file is empty."),
    "too_large": (413, "The uploaded file exceeds the maximum allowed size."),
    "malformed_pdf": (422, "The PDF could not be read and may be damaged."),
    "encrypted_pdf": (422, "Encrypted or password-protected PDFs are not supported."),
    "too_many_pages": (422, "The PDF exceeds the maximum allowed page count."),
    "unsupported_pdf": (422, "The PDF contains active or embedded content that is not supported."),
    "duplicate": (409, "This document has already been uploaded."),
}


@dataclass
class DocumentRejected(Exception):
    code: str
    existing_document_id: str | None = None

    @property
    def status_code(self) -> int:
        return REJECTIONS[self.code][0]

    @property
    def message(self) -> str:
        return REJECTIONS[self.code][1]
