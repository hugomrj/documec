"""Clasificación por reglas: tipo de documento, carpeta, confianza y etiquetas.

Es intencionalmente determinista y sin dependencias externas. Cuando se conecte un
LLM se puede reemplazar esta función sin tocar el resto de la aplicación.
"""
from __future__ import annotations

import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timezone

TYPE_KEYWORDS: dict[str, list[str]] = {
    "Factura": ["factura", "boleta", "recibo", "invoice", "nota de credito", "nota de debito"],
    "Contrato": ["contrato", "convenio", "arrendamiento", "suministro", "acuerdo", "clausula"],
    "Acta": ["acta", "reunion", "sesion", "comite", "directiva", "directorio"],
    "Política": ["politica", "manual", "procedimiento", "reglamento", "protocolo"],
    "Informe": ["informe", "reporte", "estado de cuenta", "balance", "presupuesto"],
}

TYPE_FOLDERS: dict[str, tuple[str, str]] = {
    "Factura": ("Finanzas", "/archivo/finanzas/facturas/{year}/"),
    "Contrato": ("Legal", "/archivo/legal/contratos/{year}/"),
    "Acta": ("Dirección", "/archivo/direccion/actas/{year}/"),
    "Política": ("RR. HH.", "/archivo/rrhh/politicas/"),
    "Informe": ("Finanzas", "/archivo/finanzas/informes/{year}/"),
}

FOLDER_KEYWORDS: list[tuple[str, str, list[str]]] = [
    ("RR. HH.", "/archivo/rrhh/politicas/", ["rrhh", "recursos humanos", "vacacion", "vacaciones", "nomina", "empleado", "seguridad", "manual", "politica", "reglamento", "licencia"]),
    ("Finanzas", "/archivo/finanzas/facturas/{year}/", ["factura", "pago", "contabilidad", "finanza", "presupuesto", "iva", "banco", "conciliacion", "gasto", "balance"]),
    ("Legal", "/archivo/legal/contratos/{year}/", ["contrato", "legal", "clausula", "arrendamiento", "suministro", "convenio", "demanda", "poder"]),
    ("Compras", "/archivo/compras/", ["compra", "cotizacion", "proveedor", "orden de compra", "licitacion"]),
    ("Dirección", "/archivo/direccion/actas/{year}/", ["acta", "directiva", "directorio", "gerencia", "reunion", "sesion", "comite"]),
]

UNCLASSIFIED_FOLDER = "/archivo/_por-clasificar/"


def normalize(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text or "")
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch)).lower()


@dataclass
class Classification:
    doc_type: str
    folder: str
    folder_label: str
    confidence: int
    status: str
    tags: list[str] = field(default_factory=list)
    reason: str = ""
    problems: list[str] = field(default_factory=list)


def classify(
    *,
    title: str,
    text: str,
    ext: str,
    pages: int,
    ocr_pages: int,
) -> Classification:
    fname = normalize(title)
    body = normalize(text[:8000])
    problems: list[str] = []
    year = datetime.now(timezone.utc).year

    # --- tipo ---
    best_type, best_score, type_from_name = "Otro", 0, False
    for doc_type, keywords in TYPE_KEYWORDS.items():
        name_hits = sum(1 for kw in keywords if kw in fname)
        body_hits = sum(1 for kw in keywords if kw in body)
        score = 3 * name_hits + body_hits
        if score > best_score:
            best_type, best_score, type_from_name = doc_type, score, name_hits > 0

    # --- carpeta ---
    if best_type in TYPE_FOLDERS:
        folder_label, folder = TYPE_FOLDERS[best_type]
        folder_hits = best_score
    else:
        folder_label, folder, best_folder_score = "Sin clasificar", "", 0
        for label, path, keywords in FOLDER_KEYWORDS:
            score = 3 * sum(1 for kw in keywords if kw in fname) + sum(
                1 for kw in keywords if kw in body
            )
            if score > best_folder_score:
                folder_label, folder, best_folder_score = label, path, score
        folder_hits = best_folder_score

    if folder:
        folder = folder.format(year=year)

    # --- confianza ---
    confidence = 30
    if best_type != "Otro":
        confidence += 30 + (10 if type_from_name else 4)
    if folder:
        confidence += min(20, 4 * folder_hits) if folder_hits else 8
    confidence = min(confidence, 98)

    if best_type == "Otro":
        confidence = min(confidence, 50)
        problems.append("No se pudo determinar el tipo de documento.")
    if not text.strip():
        confidence = min(confidence, 35)
        problems.append("No se extrajo texto legible del documento.")
    if ocr_pages:
        confidence = min(confidence, 70)
        problems.append(
            f"{ocr_pages} de {pages} página(s) se leyeron con OCR (confianza media)."
        )
    if not folder:
        problems.append("No se encontró una carpeta clara para este documento.")

    status = "archivado" if confidence >= 60 and best_type != "Otro" and text.strip() else "clasificar"
    if status == "clasificar":
        folder, folder_label = UNCLASSIFIED_FOLDER, "Sin clasificar"

    tags: list[str] = []
    for tag in (best_type, folder_label):
        if tag and tag != "Sin clasificar" and tag not in tags:
            tags.append(tag)
    if not tags:
        tags.append("Sin clasificar")

    if status == "archivado":
        reason = (
            f"Tipo «{best_type}» reconocido y carpeta «{folder_label}» sugerida "
            f"con confianza {confidence}%."
        )
    else:
        reason = (
            f"Clasificación con confianza {confidence}%: requiere revisión manual "
            f"(tipo detectado: {best_type})."
        )

    return Classification(
        doc_type=best_type,
        folder=folder,
        folder_label=folder_label,
        confidence=confidence,
        status=status,
        tags=tags,
        reason=reason,
        problems=problems,
    )
