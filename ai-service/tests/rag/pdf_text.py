"""Builds small valid PDFs that contain real extractable text (any BMP characters).

Each distinct character is encoded as one byte and mapped back to Unicode through a
ToUnicode CMap, which is how real PDFs carry non-Latin text.
"""


def _stream(body: bytes) -> bytes:
    return b"<< /Length %d >>\nstream\n" % len(body) + body + b"\nendstream"


def build_text_pdf(pages: list[str | None]) -> bytes:
    """``pages`` holds one string per page; ``None`` makes an empty (image-only style) page."""
    chars = sorted({c for text in pages if text for c in text if c != "\n"})
    assert len(chars) < 250
    code = {char: index + 1 for index, char in enumerate(chars)}

    cmap_lines = [f"<{code[c]:02X}> <{ord(c):04X}>" for c in chars]
    cmap = (
        "/CIDInit /ProcSet findresource begin 12 dict begin begincmap\n"
        "/CMapName /Adobe-Identity-UCS def /CMapType 2 def\n"
        "1 begincodespacerange <00> <FF> endcodespacerange\n"
        f"{len(cmap_lines)} beginbfchar\n" + "\n".join(cmap_lines) + "\nendbfchar\n"
        "endcmap CMapName currentdict /CMap defineresource pop end end"
    ).encode("ascii")

    objects: dict[int, bytes] = {
        3: b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /ToUnicode 4 0 R >>",
        4: _stream(cmap),
    }
    kids = []
    for index, text in enumerate(pages):
        page_num, content_num = 5 + 2 * index, 6 + 2 * index
        kids.append(f"{page_num} 0 R")
        parts = ["BT /F1 12 Tf 14 TL 20 760 Td"]
        for line in (text or "").split("\n"):
            hex_line = "".join(f"{code[c]:02X}" for c in line)
            parts.append(f"<{hex_line}> Tj T*")
        parts.append("ET")
        objects[content_num] = _stream("\n".join(parts).encode("ascii"))
        objects[page_num] = (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {content_num} 0 R >>"
        ).encode("ascii")
    objects[1] = b"<< /Type /Catalog /Pages 2 0 R >>"
    objects[2] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(pages)} >>".encode("ascii")

    out = bytearray(b"%PDF-1.4\n")
    offsets: dict[int, int] = {}
    for number in sorted(objects):
        offsets[number] = len(out)
        out += f"{number} 0 obj\n".encode() + objects[number] + b"\nendobj\n"
    xref_at = len(out)
    size = max(objects) + 1
    out += f"xref\n0 {size}\n0000000000 65535 f \n".encode()
    for number in range(1, size):
        out += f"{offsets[number]:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {size} /Root 1 0 R >>\nstartxref\n{xref_at}\n%%EOF\n".encode()
    return bytes(out)
