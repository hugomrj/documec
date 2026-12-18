from __future__ import annotations

import hashlib
from datetime import date, datetime, time, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, Response
from sqlalchemy import Text, cast, func, or_, select
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..models import Chunk, Document
from ..schemas import ClassifyIn, DocumentList, DocumentOut, Meta, doc_to_out
from ..services import classify as classify_service
from ..services import extract, storage
from ..services.qa import build_chunks

router = APIRouter(prefix="/api", tags=["documentos"])


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _event(text: str) -> dict:
    return {"at": _now().isoformat(timespec="seconds"), "text": text}


def _get_or_404(db: Session, document_id: int) -> Document:
    doc = db.get(Document, document_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Documento no encontrado.")
    return doc


def _original_path(doc: Document) -> Path:
    """Ruta física del original (soporta documentos previos a la estructura de archivo)."""
    if doc.storage_path:
        return storage.resolve(doc.storage_path)
    return settings.storage_dir / "originals" / doc.stored_name


def _process(db: Session, doc: Document, *, archive_name: bool = False) -> None:
    """(Re)extrae, clasifica y regenera los fragmentos de un documento ya guardado.

    Con `archive_name=True` (subida nueva) el fichero se renombra con la fecha y el
    hash; al reescanear se conserva el nombre para no perder trazabilidad.
    """
    path = _original_path(doc)
    if not path.exists():
        raise HTTPException(status_code=404, detail="El original archivado no está en disco.")

    extraction = extract.extract(path, doc.ext)
    markdown = extract.render_markdown(doc.name, extraction.sections)
    text = "\n".join(body for _, body in extraction.sections)

    cls = classify_service.classify(
        title=doc.name,
        text=text,
        ext=doc.ext,
        pages=extraction.pages,
        ocr_pages=extraction.ocr_pages,
    )

    doc.markdown = markdown
    doc.doc_type = cls.doc_type
    doc.folder = cls.folder
    doc.status = cls.status
    doc.confidence = cls.confidence
    doc.tags = cls.tags
    doc.pages = extraction.pages or 1
    doc.ocr_pages = extraction.ocr_pages
    doc.updated_at = _now()

    db.query(Chunk).filter(Chunk.document_id == doc.id).delete()
    for position, (section, content) in enumerate(build_chunks(markdown)):
        db.add(Chunk(document_id=doc.id, position=position, section=section[:200], content=content))

    doc.history = list(doc.history or []) + [
        _event("Texto extraído y convertido a Markdown"),
        _event(
            f"Clasificado automáticamente: {cls.doc_type} → {cls.folder_label}"
            if cls.status == "archivado"
            else "Clasificación pendiente de revisión"
        ),
    ]
    if extraction.error:
        doc.history.append(_event(extraction.error))

    if doc.storage_path:
        filename = (
            storage.archive_filename(doc.name, doc.ext, doc.sha256, doc.created_at)
            if archive_name
            else None
        )
        doc.storage_path = storage.relocate(doc.storage_path, cls.folder, filename)


@router.post("/documents", response_model=DocumentOut, status_code=201)
def upload_document(
    file: UploadFile = File(...),
    uploaded_by: str = Form("Ana Gómez"),
    db: Session = Depends(get_db),
):
    filename = file.filename or "documento"
    ext = Path(filename).suffix.lower()
    if ext not in extract.SUPPORTED_EXTS:
        formats = ", ".join(sorted(extract.SUPPORTED_EXTS))
        raise HTTPException(
            status_code=415,
            detail=f"Formato no soportado ({ext or 'sin extensión'}). Formatos válidos: {formats}.",
        )

    data = file.file.read()
    if not data:
        raise HTTPException(status_code=400, detail="El archivo está vacío.")
    if len(data) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(
            status_code=413, detail=f"El archivo supera el límite de {settings.max_upload_mb} MB."
        )

    sha256 = hashlib.sha256(data).hexdigest()
    duplicate = db.scalar(
        select(Document).where(Document.sha256 == sha256, Document.status != "descartado")
    )
    if duplicate is not None:
        return doc_to_out(duplicate)

    # Se guarda primero en incoming/ y, tras clasificar, se mueve a su carpeta de archivo.
    incoming = storage.incoming_path(sha256[:20], ext)
    if not incoming.exists():
        incoming.write_bytes(data)
    stored_name = incoming.name

    title = Path(filename).stem.strip() or "Documento"
    uploader = (uploaded_by or "Ana Gómez").strip() or "Ana Gómez"

    doc = Document(
        name=title,
        ext=ext,
        original_filename=filename,
        stored_name=stored_name,
        mime=file.content_type or "application/octet-stream",
        size_bytes=len(data),
        sha256=sha256,
        storage_path=storage.relative_path(incoming),
        uploaded_by=uploader,
        history=[
            _event(f"Subido por {uploader}"),
            _event("Original archivado"),
        ],
    )

    db.add(doc)
    db.flush()
    _process(db, doc, archive_name=True)
    db.commit()
    db.refresh(doc)
    return doc_to_out(doc)


@router.get("/documents", response_model=DocumentList)
def list_documents(
    q: str | None = Query(default=None),
    type: str | None = Query(default=None),
    ext: str | None = Query(default=None),
    status: str | None = Query(default=None),
    by: str | None = Query(default=None),
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
    sort: str = Query(default="recent", pattern="^(recent|name|oldest)$"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    include_discarded: bool = Query(default=False),
    db: Session = Depends(get_db),
):
    stmt = select(Document)
    if not include_discarded:
        stmt = stmt.where(Document.status != "descartado")
    if status:
        stmt = stmt.where(Document.status == status)
    if type:
        stmt = stmt.where(Document.doc_type == type)
    if ext:
        stmt = stmt.where(Document.ext == ext)
    if by:
        stmt = stmt.where(Document.uploaded_by == by)

    if q and q.strip():
        like = f"%{q.strip().lower()}%"
        stmt = stmt.where(
            or_(
                func.lower(Document.name).like(like),
                func.lower(Document.markdown).like(like),
                func.lower(cast(Document.tags, Text)).like(like),
            )
        )

    def _date(value: str, end: bool) -> datetime:
        try:
            parsed = date.fromisoformat(value)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=f"Fecha inválida: {value}") from exc
        return datetime.combine(parsed, time.max if end else time.min, tzinfo=timezone.utc)

    if date_from:
        stmt = stmt.where(Document.created_at >= _date(date_from, False))
    if date_to:
        stmt = stmt.where(Document.created_at <= _date(date_to, True))

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0

    if sort == "name":
        stmt = stmt.order_by(func.lower(Document.name).asc(), Document.id.asc())
    elif sort == "oldest":
        stmt = stmt.order_by(Document.created_at.asc(), Document.id.asc())
    else:
        stmt = stmt.order_by(Document.created_at.desc(), Document.id.desc())

    docs = db.scalars(stmt.offset(offset).limit(limit)).all()
    return DocumentList(total=total, items=[doc_to_out(doc) for doc in docs])


@router.get("/documents/{document_id}", response_model=DocumentOut)
def get_document(document_id: int, db: Session = Depends(get_db)):
    return doc_to_out(_get_or_404(db, document_id))


@router.get("/documents/{document_id}/markdown")
def get_markdown(document_id: int, db: Session = Depends(get_db)):
    doc = _get_or_404(db, document_id)
    return Response(content=doc.markdown or "", media_type="text/markdown; charset=utf-8")


@router.get("/documents/{document_id}/download")
def download_document(document_id: int, db: Session = Depends(get_db)):
    doc = _get_or_404(db, document_id)
    path = _original_path(doc)
    if not path.exists():
        raise HTTPException(status_code=404, detail="El original archivado no está en disco.")
    return FileResponse(path, filename=doc.original_filename, media_type=doc.mime)


@router.patch("/documents/{document_id}/classify", response_model=DocumentOut)
def classify_document(
    document_id: int, payload: ClassifyIn, db: Session = Depends(get_db)
):
    doc = _get_or_404(db, document_id)
    if doc.status == "descartado":
        raise HTTPException(status_code=409, detail="El documento está descartado.")

    if payload.action == "descartar":
        doc.status = "descartado"
        if doc.storage_path:
            doc.storage_path = storage.relocate(doc.storage_path, storage.DISCARDED_FOLDER)
        doc.history = list(doc.history or []) + [_event("Documento descartado")]
        db.commit()
        db.refresh(doc)
        return doc_to_out(doc)

    if payload.action == "reescanear":
        doc.status = "proceso"
        db.commit()
        _process(db, doc)
        db.commit()
        db.refresh(doc)
        return doc_to_out(doc)

    # aceptar
    folder = (payload.folder or doc.folder or "").strip()
    if not folder:
        raise HTTPException(status_code=422, detail="Debes indicar una carpeta.")
    doc.folder = folder
    if doc.storage_path:
        doc.storage_path = storage.relocate(doc.storage_path, folder)
    if payload.type:
        doc.doc_type = payload.type
    if payload.tags is not None:
        doc.tags = payload.tags
    elif doc.doc_type and doc.doc_type not in (doc.tags or []):
        doc.tags = list(doc.tags or []) + [doc.doc_type]
    doc.status = "archivado"
    doc.confidence = max(doc.confidence, 90)
    doc.updated_at = _now()
    doc.history = list(doc.history or []) + [
        _event(f"Clasificación aceptada manualmente → {doc.folder}")
    ]
    db.commit()
    db.refresh(doc)
    return doc_to_out(doc)


@router.delete("/documents/{document_id}", response_model=DocumentOut)
def discard_document(document_id: int, db: Session = Depends(get_db)):
    doc = _get_or_404(db, document_id)
    if doc.status != "descartado":
        doc.status = "descartado"
        if doc.storage_path:
            doc.storage_path = storage.relocate(doc.storage_path, storage.DISCARDED_FOLDER)
        doc.history = list(doc.history or []) + [_event("Documento descartado")]
        db.commit()
        db.refresh(doc)
    return doc_to_out(doc)


@router.get("/meta", response_model=Meta)
def get_meta(db: Session = Depends(get_db)):
    docs = db.scalars(select(Document).where(Document.status != "descartado")).all()
    counts: dict[str, int] = {}
    for doc in docs:
        counts[doc.status] = counts.get(doc.status, 0) + 1
    return Meta(
        types=sorted({doc.doc_type for doc in docs}),
        exts=sorted({doc.ext for doc in docs}),
        uploaders=sorted({doc.uploaded_by for doc in docs}),
        folders=sorted({doc.folder for doc in docs}),
        counts=counts,
        total=len(docs),
    )
