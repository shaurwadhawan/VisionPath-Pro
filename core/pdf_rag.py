import re
from dataclasses import dataclass
from typing import List, Tuple, Dict
import fitz  # PyMuPDF (yep… this one actually works reliably for PDFs)

# tiny container so we always keep page number + text together
# (page numbers matter later for citations like [Manual p.3])
@dataclass
class PageChunk:
    page: int
    text: str


def _clean(s: str) -> str:
    # normalize text so our super-basic retrieval isn't totally useless
    # also keeps token count down when we build context (quick win for RAG)
    s = s.lower()

    # quick fix: re.sub is kinda overkill here but it keeps the token count down
    # for the RAG context window + makes scoring less noisy
    s = re.sub(r"\s+", " ", s)

    # strip weird chars (pdfs love random bullets + unicode junk)
    s = re.sub(r"[^a-z0-9\s\-]", " ", s)

    # collapse spaces again because the previous replace creates doubles
    s = re.sub(r"\s+", " ", s).strip()
    return s


def extract_pages(pdf_bytes: bytes) -> List[PageChunk]:
    # open pdf from bytes (streamlit uploader gives bytes so we don’t need temp files)
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")

    pages: List[PageChunk] = []
    for i, page in enumerate(doc, start=1):
        # "text" mode is usually best balance (layout mode gets messy fast)
        pages.append(PageChunk(page=i, text=page.get_text("text") or ""))

    # NOTE: doc closes when it goes out of scope, PyMuPDF handles it fine here
    return pages


def chunk_pages(
    pages: List[PageChunk],
    chunk_size_chars: int = 1400,
    overlap_chars: int = 200
) -> List[PageChunk]:
    # split each page into overlapping chunks so retrieval has something to latch onto
    # overlap helps when a rule starts at bottom of one chunk and continues into next
    chunks: List[PageChunk] = []

    for p in pages:
        t = p.text.strip()
        if not t:
            continue  # blank page / scanned image / whatever

        start = 0
        while start < len(t):
            end = min(len(t), start + chunk_size_chars)
            chunks.append(PageChunk(page=p.page, text=t[start:end]))

            # overlap trick (otherwise you lose context right at the boundaries)
            start = max(end - overlap_chars, end)

    return chunks


def retrieve(chunks: List[PageChunk], query: str, k: int = 4) -> List[PageChunk]:
    # dead simple keyword overlap scoring
    # not fancy embeddings, but honestly good enough for hacky manual RAG
    q = _clean(query)
    q_tokens = set(q.split())

    if not q_tokens:
        return chunks[:k]  # if query somehow empty, just return first few chunks

    scored: List[Tuple[float, PageChunk]] = []
    for c in chunks:
        ct = _clean(c.text)
        c_tokens = ct.split()
        if not c_tokens:
            continue

        # simple overlap scoring + tiny length normalization
        # (otherwise long chunks win just because they're long)
        overlap = sum(1 for tok in c_tokens if tok in q_tokens)
        score = overlap / (len(c_tokens) ** 0.5)

        if score > 0:
            scored.append((score, c))

    scored.sort(key=lambda x: x[0], reverse=True)
    top = [c for _, c in scored[:k]]
    return top


def build_context_snippet(top_chunks: List[PageChunk], max_chars: int = 3200) -> str:
    # build the manual context string that gets injected into the prompt
    # hard cap max_chars so we don’t blow the model context window
    out = []
    total = 0

    for c in top_chunks:
        snippet = c.text.strip()

        # page tag is important (we use it later for citations / "audit-ready" vibes)
        header = f"[Manual p.{c.page}] "
        piece = header + snippet

        # keep it under max_chars (don’t let the manual drown the image analysis)
        if total + len(piece) > max_chars:
            remaining = max_chars - total

            # if we have basically no space left, don’t bother adding a broken fragment
            if remaining > 80:
                out.append(piece[:remaining])
            break

        out.append(piece)
        total += len(piece)

    return "\n\n".join(out).strip()
