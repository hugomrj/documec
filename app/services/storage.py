"""Organización física del archivo en disco.

Estructura estándar (fondo → área → serie → año → documento):

    storage/
      archivo/
        <area>/<serie>/<año>/<fecha>_<nombre>__<sha8><ext>
        _por-clasificar/
        _descartados/
      incoming/     # temporal durante la subida
      archivo.db    # SQLite (si se usa el motor por defecto)

La ruta lógica que ve el usuario (`/archivo/legal/contratos/2026/`) y la ruta
física son la misma: `folder_to_relative_dir` solo traduce el prefijo y sanea
los segmentos.
"""
from __future__ import annotations

import re
import shutil
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy.orm import Session

from ..config import settings

ARCHIVE_DIR = "archivo"
INCOMING_DIR = "incoming"
UNCLASSIFIED_FOLDER = "/archivo/_por-clasificar/"
DISCARDED_FOLDER = "/archivo/_descartados/"


def sanitize(value: str) -> str:
    """Convierte un texto en un nombre de fichero/carpeta seguro."""
    normalized = unicodedata.normalize("NFKD", value or "")
    plain = "".join(ch for ch in normalized if not unicodedata.combining(ch))
    # Se conservan guiones bajos iniciales: las carpetas de sistema
    # (_por-clasificar, _descartados) forman parte de la estructura del archivo.
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", plain).strip(".")
    return cleaned[:120] or "documento"


def folder_to_relative_dir(folder: str) -> Path:
    """`/archivo/legal/contratos/2026/` → Path('archivo/legal/contratos/2026')`."""
    raw = (folder or UNCLASSIFIED_FOLDER).replace("\\", "/")
    parts = [part for part in raw.split("/") if part and part not in (".", "..")]
    if parts and parts[0] == ARCHIVE_DIR:
        parts = parts[1:]
    if not parts:
        parts = ["_por-clasificar"]
    return Path(ARCHIVE_DIR, *[sanitize(part) for part in parts])


def archive_filename(
    name: str, ext: str, sha256: str, when: datetime | None = None
) -> str:
    """`2026-10-23_Factura_0456__a1b2c3d4.pdf`."""
    moment = when or datetime.now(timezone.utc)
    suffix = ext if ext.startswith(".") else f".{ext}"
    return f"{moment:%Y-%m-%d}_{sanitize(name)}__{sha256[:8]}{suffix.lower()}"


def relative_path(path: Path) -> str:
    return path.resolve().relative_to(settings.storage_dir.resolve()).as_posix()


def resolve(storage_path: str) -> Path:
    """Resuelve una ruta relativa a storage/ sin permitir escapar del directorio."""
    root = settings.storage_dir.resolve()
    target = (root / storage_path).resolve()
    if target != root and root not in target.parents:
        raise ValueError("Ruta de almacenamiento inválida.")
    return target


def incoming_path(token: str, ext: str) -> Path:
    """Fichero temporal mientras se extrae y clasifica el documento."""
    directory = settings.storage_dir / INCOMING_DIR
    directory.mkdir(parents=True, exist_ok=True)
    return directory / f"{token}{ext}"


def relocate(storage_path: str, folder: str, filename: str | None = None) -> str:
    """Mueve el original a la carpeta destino y devuelve la nueva ruta relativa."""
    current = resolve(storage_path)
    destination_dir = settings.storage_dir / folder_to_relative_dir(folder)
    destination = destination_dir / (filename or current.name)
    if destination.resolve() == current.resolve():
        return relative_path(current)
    destination_dir.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        destination.unlink()
    shutil.move(str(current), str(destination))
    return relative_path(destination)


def migrate_legacy(db: Session) -> int:
    """Pasa los originales antiguos (storage/originals) a la estructura de archivo."""
    from ..models import Document

    legacy_root = settings.storage_dir / "originals"
    moved = 0
    docs = db.query(Document).filter(Document.storage_path.is_(None)).all()
    for doc in docs:
        legacy = legacy_root / doc.stored_name
        if not legacy.exists():
            continue
        relative_dir = folder_to_relative_dir(doc.folder)
        destination = (
            settings.storage_dir
            / relative_dir
            / archive_filename(doc.name, doc.ext, doc.sha256, doc.created_at)
        )
        destination.parent.mkdir(parents=True, exist_ok=True)
        if destination.exists():
            destination.unlink()
        shutil.move(str(legacy), str(destination))
        doc.storage_path = relative_path(destination)
        moved += 1
    if moved:
        db.commit()
    return moved
