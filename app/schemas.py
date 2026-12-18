import re
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from .models import Document


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    type: str
    ext: str
    status: str
    confidence: int
    folder: str
    uploaded_by: str
    tags: list[str]
    pages: int
    ocr_pages: int
    size_bytes: int
    sha256: str
    storage_path: str | None
    original_filename: str
    preview: str
    history: list[dict]
    created_at: datetime
    updated_at: datetime


class DocumentList(BaseModel):
    total: int
    items: list[DocumentOut]


class ClassifyIn(BaseModel):
    action: str = Field(default="aceptar", pattern="^(aceptar|descartar|reescanear)$")
    folder: str | None = None
    type: str | None = None
    tags: list[str] | None = None


class Meta(BaseModel):
    types: list[str]
    exts: list[str]
    uploaders: list[str]
    folders: list[str]
    counts: dict[str, int]
    total: int


class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=1000)
    document_ids: list[int] | None = None
    top_k: int = Field(default=5, ge=1, le=10)


class Source(BaseModel):
    n: int
    document_id: int
    name: str
    ext: str
    section: str
    quote: str
    ocr_warning: bool = False


class AskResponse(BaseModel):
    question: str
    answer: str
    mode: str
    sources: list[Source]


def _preview(markdown: str, limit: int = 700) -> str:
    text = re.sub(r"[#*`>|_-]{1,}", " ", markdown)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:limit] + ("…" if len(text) > limit else "")


def doc_to_out(doc: Document) -> DocumentOut:
    return DocumentOut(
        id=doc.id,
        name=doc.name,
        type=doc.doc_type,
        ext=doc.ext,
        status=doc.status,
        confidence=doc.confidence,
        folder=doc.folder,
        uploaded_by=doc.uploaded_by,
        tags=list(doc.tags or []),
        pages=doc.pages,
        ocr_pages=doc.ocr_pages,
        size_bytes=doc.size_bytes,
        sha256=doc.sha256,
        storage_path=doc.storage_path,
        original_filename=doc.original_filename,
        preview=_preview(doc.markdown or ""),
        history=list(doc.history or []),
        created_at=doc.created_at,
        updated_at=doc.updated_at,
    )
