"""Extracción de texto de los formatos soportados y armado del Markdown."""
from __future__ import annotations

import io
import shutil
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from ..config import settings

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff", ".bmp"}
TEXT_EXTS = {".txt", ".md", ".markdown", ".csv"}
SUPPORTED_EXTS = {".pdf", ".docx", ".xlsx"} | IMAGE_EXTS | TEXT_EXTS


@dataclass
class Extraction:
    sections: list[tuple[str, str]] = field(default_factory=list)
    pages: int = 0
    ocr_pages: int = 0
    error: str | None = None

    @property
    def has_text(self) -> bool:
        return any(text.strip() for _, text in self.sections)


@lru_cache(maxsize=1)
def ocr_available() -> bool:
    if not settings.ocr_enabled:
        return False
    if shutil.which("tesseract") is None:
        return False
    try:
        import pytesseract  # noqa: F401
    except Exception:
        return False
    return True


def _ocr_image(image) -> str:
    import pytesseract

    try:
        return pytesseract.image_to_string(image, lang=settings.ocr_lang).strip()
    except Exception:
        # Si falta el idioma configurado, intenta con el de por defecto.
        return pytesseract.image_to_string(image).strip()


def _image_to_pil(data: bytes):
    from PIL import Image

    img = Image.open(io.BytesIO(data))
    if img.mode not in ("L", "RGB"):
        img = img.convert("RGB")
    return img


def _extract_pdf(path: Path) -> Extraction:
    import pymupdf

    result = Extraction()
    with pymupdf.open(path) as pdf:
        result.pages = pdf.page_count
        for index, page in enumerate(pdf, start=1):
            text = (page.get_text("text") or "").strip()
            if len(text) < 20 and ocr_available():
                try:
                    pix = page.get_pixmap(dpi=200)
                    text = _ocr_image(_image_to_pil(pix.tobytes("png")))
                    result.ocr_pages += 1
                except Exception:
                    pass
            result.sections.append((f"Página {index}", text))
    return result


def _docx_table_md(table) -> str:
    rows = [[cell.text.strip().replace("\n", " ") for cell in row.cells] for row in table.rows]
    if not rows:
        return ""
    width = max(len(r) for r in rows)
    rows = [r + [""] * (width - len(r)) for r in rows]
    header = "| " + " | ".join(rows[0]) + " |"
    sep = "|" + "|".join(["---"] * width) + "|"
    body = ["| " + " | ".join(r) + " |" for r in rows[1:]]
    return "\n".join([header, sep, *body])


def _extract_docx(path: Path) -> Extraction:
    import docx

    document = docx.Document(str(path))
    parts: list[str] = []
    for paragraph in document.paragraphs:
        text = paragraph.text.strip()
        if not text:
            continue
        style = (paragraph.style.name if paragraph.style is not None else "") or ""
        if style.lower().startswith("heading"):
            parts.append(f"### {text}")
        elif style.lower().startswith("title"):
            parts.append(f"## {text}")
        else:
            parts.append(text)
    for table in document.tables:
        table_md = _docx_table_md(table)
        if table_md:
            parts.append(table_md)
    return Extraction(sections=[("Contenido", "\n\n".join(parts))], pages=1)


def _extract_xlsx(path: Path) -> Extraction:
    from openpyxl import load_workbook

    workbook = load_workbook(filename=str(path), read_only=True, data_only=True)
    sections: list[tuple[str, str]] = []
    try:
        for sheet in workbook.worksheets:
            rows: list[list[str]] = []
            for row in sheet.iter_rows(values_only=True):
                if len(rows) >= 500:
                    break
                values = ["" if v is None else str(v) for v in row]
                if any(v.strip() for v in values):
                    rows.append(values)
            if not rows:
                continue
            width = max(len(r) for r in rows)
            rows = [r + [""] * (width - len(r)) for r in rows]
            header = "| " + " | ".join(rows[0]) + " |"
            sep = "|" + "|".join(["---"] * width) + "|"
            body = ["| " + " | ".join(r) + " |" for r in rows[1:]]
            sections.append((f"Hoja {sheet.title}", "\n".join([header, sep, *body])))
    finally:
        workbook.close()
    return Extraction(sections=sections, pages=max(1, len(sections)))


def _extract_image(path: Path) -> Extraction:
    if not ocr_available():
        return Extraction(
            sections=[("Imagen", "")],
            pages=1,
            error="OCR no disponible: instala tesseract o activa OCR_ENABLED.",
        )
    text = _ocr_image(_image_to_pil(path.read_bytes()))
    return Extraction(sections=[("Imagen", text)], pages=1, ocr_pages=1)


def _extract_text(path: Path) -> Extraction:
    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        text = raw.decode("latin-1", errors="replace")
    return Extraction(sections=[("Contenido", text.strip())], pages=1)


def extract(path: Path, ext: str) -> Extraction:
    ext = ext.lower()
    try:
        if ext == ".pdf":
            return _extract_pdf(path)
        if ext == ".docx":
            return _extract_docx(path)
        if ext == ".xlsx":
            return _extract_xlsx(path)
        if ext in IMAGE_EXTS:
            return _extract_image(path)
        if ext in TEXT_EXTS:
            return _extract_text(path)
        return Extraction(error=f"Formato no soportado: {ext}")
    except Exception as exc:  # un fallo de lectura no debe tumbar la subida
        return Extraction(error=f"No se pudo extraer texto: {exc}")


def render_markdown(title: str, sections: list[tuple[str, str]]) -> str:
    blocks = [f"# {title}"]
    for section, body in sections:
        body = (body or "").strip() or "_(sin texto extraíble)_"
        blocks.append(f"## {section}\n\n{body}")
    return "\n\n".join(blocks).strip() + "\n"
