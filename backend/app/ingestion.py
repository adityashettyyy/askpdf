import re
import uuid
import ftfy
from pypdf import PdfReader
from . import config

CODE_FENCE_RE = re.compile(r"```.*?```", re.DOTALL)


def extract_text_from_pdf(path):
    reader = PdfReader(str(path))
    pages = []
    for i, page in enumerate(reader.pages):
        pages.append((i + 1, ftfy.fix_text(page.extract_text() or "")))
    return pages  # list of (page_number, text)


def extract_text_from_txt(path):
    # errors="replace" rather than "ignore": a byte that can't be read as the
    # guessed encoding becomes a visible placeholder instead of silently
    # vanishing, and ftfy.fix_text below repairs the much more common case -
    # text that decoded "successfully" but as the wrong encoding, producing
    # mojibake like "â€“" for an em dash. Both problems have the same root
    # cause (the file wasn't written as clean UTF-8, often from a Word/Notion
    # export), so both get handled at ingestion time rather than leaking into
    # every chunk downstream.
    text = ftfy.fix_text(path.read_text(errors="replace"))
    return [(None, text)]


def _split_paragraphs_preserving_code(text):
    """Split into units that are either a whole fenced code block or a paragraph."""
    units = []
    last_end = 0
    for m in CODE_FENCE_RE.finditer(text):
        before = text[last_end:m.start()]
        units.extend(p.strip() for p in re.split(r"\n\s*\n", before) if p.strip())
        units.append(m.group(0).strip())
        last_end = m.end()
    tail = text[last_end:]
    units.extend(p.strip() for p in re.split(r"\n\s*\n", tail) if p.strip())
    return units


_SENTENCE_BREAK = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(\[])")
_LIST_MARKER = re.compile(r"^(\d+|[A-Za-z])[.)]$")


def _split_oversized(unit, target):
    """Break a block that is bigger than one chunk into sentence-sized pieces.

    PDF text extraction usually returns hard-wrapped lines with NO blank lines
    between paragraphs, so a whole page arrives as a single "paragraph". Splitting
    only on blank lines would then make every page one huge chunk, far above the
    target size and too coarse for retrieval to point at the right passage. Here the
    lines are re-flowed into running text and cut at sentence boundaries; the packer
    in chunk_page() then groups the sentences back up to the target size.
    Code blocks are never touched.
    """
    if len(unit) <= target or unit.startswith("```"):
        return [unit]
    flowed = re.sub(r"\s*\n\s*", " ", unit).strip()
    pieces = []
    carry = ""
    for sentence in _SENTENCE_BREAK.split(flowed):
        sentence = (carry + " " + sentence).strip() if carry else sentence
        carry = ""
        if _LIST_MARKER.match(sentence):
            carry = sentence  # "1." from a numbered heading belongs with the text after it
            continue
        pieces.append(sentence)
    if carry:
        pieces.append(carry)
    # A single run-on sentence longer than the target is hard-wrapped on word boundaries.
    out = []
    for piece in pieces:
        while len(piece) > target * 1.5:
            cut = piece.rfind(" ", 0, target)
            cut = cut if cut > 0 else target
            out.append(piece[:cut].strip())
            piece = piece[cut:].strip()
        out.append(piece)
    return out


def chunk_page(text, target=config.CHUNK_TARGET_CHARS, overlap=config.CHUNK_OVERLAP_CHARS):
    units = [piece for unit in _split_paragraphs_preserving_code(text) for piece in _split_oversized(unit, target)]
    chunks = []
    buf = ""
    for unit in units:
        is_code = unit.startswith("```")
        if is_code and len(unit) > target * 1.5:
            # oversized code block: keep it whole as its own chunk rather than truncate
            if buf:
                chunks.append(buf.strip())
                buf = ""
            chunks.append(unit)
            continue
        candidate = (buf + "\n\n" + unit).strip() if buf else unit
        if len(candidate) > target and buf:
            chunks.append(buf.strip())
            # carry a tail of the previous chunk forward for continuity
            # (guard overlap=0: buf[-0:] is the WHOLE buffer, which made chunks grow without bound)
            tail = (buf[-overlap:] if len(buf) > overlap else buf) if overlap > 0 else ""
            buf = (tail + "\n\n" + unit).strip()
        else:
            buf = candidate
    if buf.strip():
        chunks.append(buf.strip())
    return [c for c in chunks if len(c) > 20]


def ingest_document(path, filename, title=None, chunk_chars=None):
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        pages = extract_text_from_pdf(path)
    else:
        pages = extract_text_from_txt(path)

    doc_id = str(uuid.uuid4())[:8]
    title = title or filename.rsplit(".", 1)[0]

    chunk_rows = []
    chunk_index = 0
    for page_num, page_text in pages:
        pieces = chunk_page(page_text, target=chunk_chars) if chunk_chars else chunk_page(page_text)
        for chunk_text in pieces:
            chunk_id = f"{doc_id}-{chunk_index}"
            chunk_rows.append((chunk_id, doc_id, title, chunk_index, chunk_text, page_num))
            chunk_index += 1

    return doc_id, title, chunk_rows