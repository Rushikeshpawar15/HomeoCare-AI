import os
from langchain_community.document_loaders import (
    PyPDFLoader, PyMuPDFLoader, TextLoader, Docx2txtLoader,
)

SUPPORTED = (".pdf", ".txt", ".md", ".docx")


def load_file(path):
    """Load one file into a list of LangChain documents."""
    ext = os.path.splitext(path)[1].lower()

    if ext == ".pdf":
        try:
            return PyPDFLoader(path).load()
        except Exception as e:
            print(f"! pypdf failed on {os.path.basename(path)} ({type(e).__name__}), trying PyMuPDF")
            return PyMuPDFLoader(path).load()
    if ext in (".txt", ".md"):
        return TextLoader(path, encoding="utf-8", autodetect_encoding=True).load()
    if ext == ".docx":
        return Docx2txtLoader(path).load()

    raise ValueError(f"Unsupported file type: {ext}")


def load_documents(folder):
    """Load every supported file in a folder. Unreadable files are skipped."""
    docs = []
    for file in sorted(os.listdir(folder)):
        if not file.lower().endswith(SUPPORTED):
            continue
        try:
            pages = load_file(os.path.join(folder, file))
            print(f"  {file}: {len(pages)} pages")
            docs.extend(pages)
        except Exception as e:
            print(f"! Skipping {file}: {e}")
    return docs
