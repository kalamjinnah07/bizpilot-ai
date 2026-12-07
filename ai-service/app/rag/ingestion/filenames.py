import re
import unicodedata

MAX_DISPLAY_LENGTH = 100
_PATH_SEPARATORS = re.compile(r"[\\/]")
_DISALLOWED = re.compile(r"[^\w .()\-]", re.UNICODE)


def has_pdf_extension(filename: str | None) -> bool:
    if not filename:
        return False
    return _PATH_SEPARATORS.split(filename)[-1].lower().endswith(".pdf")


def sanitize_display_name(filename: str | None) -> str:
    """Return a safe name for DISPLAY ONLY. It is never used to build a filesystem path."""
    base = _PATH_SEPARATORS.split(filename or "")[-1]
    base = unicodedata.normalize("NFKC", base)
    base = _DISALLOWED.sub("", base)
    base = re.sub(r"\s+", " ", base)
    base = re.sub(r"\.{2,}", ".", base).strip(" .")
    stem = base[:-4] if base.lower().endswith(".pdf") else base
    stem = stem.strip(" .")[: MAX_DISPLAY_LENGTH - 4] or "document"
    return f"{stem}.pdf"
