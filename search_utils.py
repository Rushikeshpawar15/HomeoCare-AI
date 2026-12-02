import os
import re

STOP = {
    "the", "and", "for", "you", "give", "check", "from", "with", "what", "which", "that", "this",
    "have", "has", "are", "was", "were", "can", "could", "would", "should", "tell", "about", "show",
    "please", "list", "any", "all", "me", "my", "in", "of", "to", "a", "an", "is", "it", "on", "do",
    "does", "how", "who", "when", "where", "why", "pdf", "document", "documents", "notes", "note",
    "file", "files", "paper", "papers", "data", "copy", "final",
}


def name_of(source):
    return re.split(r"[\\/]", source or "")[-1]


def words(text):
    """Lowercase words, with a trailing plural 's' removed."""
    out = []
    for w in re.findall(r"[a-z0-9]+", (text or "").lower()):
        out.append(w[:-1] if len(w) > 3 and w.endswith("s") else w)
    return out


def mentioned_docs(question, filenames):
    """Files whose distinctive name words appear in the question (e.g. 'allen')."""
    q = set(words(question))
    hits = []
    for fn in filenames:
        tokens = [t for t in words(os.path.splitext(fn)[0]) if len(t) >= 4 and t not in STOP]
        if tokens and any(t in q for t in tokens):
            hits.append(fn)
    return hits


def rerank(question, docs, k):
    """Prefer chunks that literally contain the question's keywords; keep semantic order otherwise."""
    kw = {w for w in words(question) if len(w) >= 3 and w not in STOP}
    scored = []
    for rank, d in enumerate(docs):
        text = set(words(d.page_content))
        scored.append((-len(kw & text), rank, d))
    scored.sort(key=lambda x: (x[0], x[1]))
    return [d for _, _, d in scored[:k]]