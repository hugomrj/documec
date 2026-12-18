from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import relationship

from .database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Document(Base):
    __tablename__ = "documents"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(300), nullable=False, index=True)
    doc_type = Column(String(80), nullable=False, default="Otro", index=True)
    ext = Column(String(16), nullable=False)
    original_filename = Column(String(400), nullable=False)
    stored_name = Column(String(300), nullable=False)
    mime = Column(String(120), nullable=False, default="application/octet-stream")
    size_bytes = Column(Integer, nullable=False, default=0)
    sha256 = Column(String(64), nullable=False, index=True)
    # Ruta relativa al directorio storage/, p. ej.
    # "archivo/legal/contratos/2026/2026-10-23_Contrato__a1b2c3d4.pdf"
    storage_path = Column(String(500), nullable=True, index=True)

    markdown = Column(Text, nullable=False, default="")
    folder = Column(String(300), nullable=False, default="/archivo/_por-clasificar/")
    status = Column(String(20), nullable=False, default="proceso", index=True)
    confidence = Column(Integer, nullable=False, default=0)
    tags = Column(JSON, nullable=False, default=list)
    pages = Column(Integer, nullable=False, default=0)
    ocr_pages = Column(Integer, nullable=False, default=0)
    uploaded_by = Column(String(120), nullable=False, default="Ana Gómez")
    history = Column(JSON, nullable=False, default=list)

    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    chunks = relationship(
        "Chunk", back_populates="document", cascade="all, delete-orphan", passive_deletes=True
    )


class Chunk(Base):
    """Fragmento de texto listo para recuperar y citar en el asistente."""

    __tablename__ = "chunks"

    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(
        Integer, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    position = Column(Integer, nullable=False, default=0)
    section = Column(String(200), nullable=False, default="Contenido")
    content = Column(Text, nullable=False)

    document = relationship("Document", back_populates="chunks")
