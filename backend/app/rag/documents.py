"""Bundled knowledge-base documents and plain text extraction."""

import hashlib
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

CORPUS_DIR = Path(__file__).resolve().parent / "corpus"


@dataclass(frozen=True)
class SourceDocument:
    id: str
    title: str
    filename: str
    text: str

    @property
    def content_hash(self) -> str:
        return hashlib.sha256(self.text.encode("utf-8")).hexdigest()


def extract_text(filename: str, data: bytes) -> str:
    """Read UTF-8 text, or extract text from a PDF when one is supplied."""
    if filename.lower().endswith(".pdf"):
        from pypdf import PdfReader

        reader = PdfReader(BytesIO(data))
        return "\n".join((page.extract_text() or "") for page in reader.pages).strip()
    return data.decode("utf-8").strip()


def load_corpus(directory: Path = CORPUS_DIR) -> list[SourceDocument]:
    documents = []
    for path in sorted(directory.glob("*")):
        if not path.is_file() or path.suffix.lower() not in {".md", ".txt", ".pdf"}:
            continue
        text = extract_text(path.name, path.read_bytes())
        title = text.splitlines()[0].strip() if text else path.stem
        documents.append(SourceDocument(id=path.stem, title=title, filename=path.name, text=text))
    return documents
