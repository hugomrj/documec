#!/usr/bin/env python3
"""Genera documentos de ejemplo y los sube a la API de Archivo Central.

Uso (con el servidor levantado):
    python scripts/seed_demo.py
    API_URL=http://127.0.0.1:8010 python scripts/seed_demo.py
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

import httpx

API_URL = os.getenv("API_URL", "http://127.0.0.1:8000").rstrip("/")


def make_pdf(path: Path, title: str, paragraphs: list[str]) -> None:
    import pymupdf

    doc = pymupdf.open()
    page = doc.new_page()
    text = title + "\n\n" + "\n\n".join(paragraphs)
    page.insert_textbox(pymupdf.Rect(50, 50, 545, 790), text, fontsize=12, fontname="helv")
    doc.save(path)
    doc.close()


def make_docx(path: Path, title: str, paragraphs: list[str]) -> None:
    import docx

    document = docx.Document()
    document.add_heading(title, level=1)
    for paragraph in paragraphs:
        document.add_paragraph(paragraph)
    document.save(path)


def make_png(path: Path, lines: list[str]) -> None:
    from PIL import Image, ImageDraw, ImageFont

    image = Image.new("RGB", (1300, 420), "white")
    draw = ImageDraw.Draw(image)
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 40)
    except Exception:
        font = ImageFont.load_default()
    for index, line in enumerate(lines):
        draw.text((40, 60 + index * 90), line, fill="black", font=font)
    image.save(path)


def build_samples(folder: Path) -> list[Path]:
    files: list[Path] = []

    factura = folder / "Factura_0456.pdf"
    make_pdf(
        factura,
        "FACTURA N. 0456",
        [
            "Cliente: Ejemplo S.A.",
            "Fecha: 22/10/2026",
            "Concepto: Servicio de mantenimiento mensual.",
            "Monto total: 1.500.000.",
        ],
    )
    files.append(factura)

    politica = folder / "Politica_vacaciones.pdf"
    make_pdf(
        politica,
        "POLITICA DE VACACIONES",
        [
            "Alcance: aplica a todo el personal.",
            "El personal con mas de 5 y hasta 10 anos de antiguedad tendra derecho a 18 dias "
            "habiles de vacaciones por ano, divisibles en hasta dos periodos.",
            "La solicitud se presenta al jefe directo con 30 dias de anticipacion.",
        ],
    )
    files.append(politica)

    acta = folder / "Acta_reunion_directiva.docx"
    make_docx(
        acta,
        "Acta de reunion directiva",
        [
            "Fecha: 17/10/2026",
            "Se acuerda revisar la politica de vacaciones vigente y presentar una propuesta "
            "en la proxima reunion.",
            "Presupuesto anual aprobado.",
        ],
    )
    files.append(acta)

    manual = folder / "Manual_seguridad.docx"
    make_docx(
        manual,
        "Manual de seguridad",
        [
            "Alcance: aplica a todas las sedes.",
            "En caso de evacuacion, seguir las rutas senalizadas y reunirse en el punto de encuentro.",
        ],
    )
    files.append(manual)

    scan = folder / "Factura_0431_scan.png"
    make_png(scan, ["Factura 0431 - Cliente Ejemplo S.A.", "Mantenimiento mensual - 1.500.000"])
    files.append(scan)

    return files


def main() -> int:
    try:
        httpx.get(f"{API_URL}/api/health", timeout=5)
    except Exception as exc:
        print(f"No se pudo conectar con {API_URL}: {exc}")
        print("Levanta el servidor primero: uvicorn app.main:app --reload")
        return 1

    with tempfile.TemporaryDirectory() as tmp:
        files = build_samples(Path(tmp))
        with httpx.Client(base_url=API_URL, timeout=120) as client:
            for file in files:
                with file.open("rb") as handle:
                    response = client.post(
                        "/api/documents",
                        files={"file": (file.name, handle)},
                        data={"uploaded_by": "Ana Gómez"},
                    )
                if response.status_code >= 400:
                    print(f"ERROR {file.name}: {response.status_code} {response.text}")
                    continue
                doc = response.json()
                print(
                    f"{doc['name']:<28} {doc['type']:<10} {doc['status']:<10} "
                    f"conf {doc['confidence']}%  {doc['folder']}"
                )
    print("\nListo. Abre", API_URL, "para ver el archivo.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
