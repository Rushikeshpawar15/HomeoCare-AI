import os
import re
import threading

from langchain_community.vectorstores import FAISS

from chunker import chunk_documents
from embedder import embedding
from loader import load_file
from search_utils import mentioned_docs, name_of, rerank

INDEX_DIR = "vectorstore"
DATA_DIR = "data"
TOP_K = 6          # chunks sent to the model
CANDIDATES = 40    # chunks considered before re-ranking
MAX_PAGES = 3      # best-matching pages sent to the model in full

_lock = threading.Lock()
_db = None

if os.path.exists(os.path.join(INDEX_DIR, "index.faiss")):
    _db = FAISS.load_local(INDEX_DIR, embedding, allow_dangerous_deserialization=True)


_name = name_of  # handles Windows-style paths in an index built on Windows


def _expand_to_pages(top):
    """Send whole pages, not isolated 500-character pieces, so lists stay with their headings."""
    keys = []
    for d in top:
        key = (_name(d.metadata.get("source")), d.metadata.get("page"))
        if key not in keys:
            keys.append(key)
        if len(keys) == MAX_PAGES:
            break

    out = []
    for name, page in keys:
        if page is None:  # TXT/MD files have no pages: keep just the matched piece
            out += [d for d in top if _name(d.metadata.get("source")) == name][:2]
            continue
        out += [d for d in _db.docstore._dict.values()
                if _name(d.metadata.get("source")) == name and d.metadata.get("page") == page]
    return out


class _Retriever:
    """Searches the current index so uploads are searchable immediately.

    - If the question names a file ("check the Allen notes ..."), search only that file.
    - Pull a wider set of candidates, then re-rank by keyword match.
    """

    def invoke(self, question):
        if _db is None:
            return []

        filenames = {_name(d.metadata.get("source")) for d in _db.docstore._dict.values()}
        targets = mentioned_docs(question, filenames)
        total = _db.index.ntotal

        docs = []
        if targets:
            docs = _db.similarity_search(
                question, k=CANDIDATES, fetch_k=total,
                filter=lambda m: _name(m.get("source")) in targets,
            )
        if not docs:
            docs = _db.similarity_search(question, k=CANDIDATES)

        return _expand_to_pages(rerank(question, docs, TOP_K))


retriever = _Retriever()


def _remove_chunks(filename):
    ids = [i for i, d in _db.docstore._dict.items()
           if _name(d.metadata.get("source")) == filename]
    if ids:
        _db.delete(ids)
    return len(ids)


def add_file(path):
    """Index one file (replacing any earlier version). Returns (pages, chunks)."""
    global _db
    pages = load_file(path)
    chunks = chunk_documents(pages)
    if not chunks:
        raise ValueError("No readable text found. Scanned PDFs need OCR first.")

    with _lock:
        if _db is None:
            _db = FAISS.from_documents(chunks, embedding)
        else:
            _remove_chunks(_name(path))
            _db.add_documents(chunks)
        _db.save_local(INDEX_DIR)
    return len(pages), len(chunks)


def remove_file(filename):
    with _lock:
        removed = _remove_chunks(filename) if _db is not None else 0
        if removed:
            _db.save_local(INDEX_DIR)
    path = os.path.join(DATA_DIR, filename)
    if os.path.exists(path):
        os.remove(path)
    return removed


def list_documents():
    counts = {}
    if _db is not None:
        for d in _db.docstore._dict.values():
            n = _name(d.metadata.get("source"))
            counts[n] = counts.get(n, 0) + 1
    return [{"name": n, "chunks": c} for n, c in sorted(counts.items())]