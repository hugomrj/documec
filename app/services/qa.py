"""Asistente: fragmentación, recuperación y respuesta con citas."""
from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter

from sqlalchemy.orm import Session

from ..config import settings
from ..models import Chunk, Document
from ..schemas import AskResponse, Source

STOPWORDS = {
    "para", "como", "sobre", "entre", "cuando", "donde", "porque", "pero", "esta",
    "este", "esto", "estos", "estas", "aquel", "aquella", "tiene", "tienen", "desde",
    "hasta", "segun", "cual", "cuales", "quiero", "saber", "puede", "pueden", "cual",
    "cuanto", "cuantos", "cuantas", "hay", "son", "fue", "sera", "esta", "estan",
    "por", "con", "sin", "sus", "que", "los", "las", "del", "una", "unos", "unas",
    "mas", "muy", "tambien", "solo", "todo", "toda", "todos", "todas", "cada",
}

CHUNK_SIZE = 900


def _normalize(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text or "")
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch)).lower()


def tokenize(text: str) -> list[str]:
    return [
        word
        for word in re.findall(r"[a-z0-9]{3,}", _normalize(text))
        if word not in STOPWORDS
    ]


def split_sections(markdown: str) -> list[tuple[str, str]]:
    sections: list[tuple[str, str]] = []
    current_title = "Introducción"
    current_lines: list[str] = []

    def flush() -> None:
        body = "\n".join(current_lines).strip()
        if body:
            sections.append((current_title, body))

    for line in (markdown or "").splitlines():
        if line.startswith("## "):
            flush()
            current_title = line[3:].strip() or "Contenido"
            current_lines = []
        elif line.startswith("# "):
            continue
        else:
            current_lines.append(line)
    flush()
    return sections


def _split_long(text: str, size: int = CHUNK_SIZE) -> list[str]:
    if len(text) <= size:
        return [text]
    pieces: list[str] = []
    buffer = ""
    for paragraph in text.split("\n\n"):
        paragraph = paragraph.strip()
        if not paragraph:
            continue
        if len(paragraph) > size:
            if buffer:
                pieces.append(buffer)
                buffer = ""
            for start in range(0, len(paragraph), size):
                pieces.append(paragraph[start : start + size])
            continue
        candidate = f"{buffer}\n\n{paragraph}" if buffer else paragraph
        if len(candidate) > size:
            pieces.append(buffer)
            buffer = paragraph
        else:
            buffer = candidate
    if buffer:
        pieces.append(buffer)
    return [piece for piece in pieces if piece.strip()]


def build_chunks(markdown: str) -> list[tuple[str, str]]:
    chunks: list[tuple[str, str]] = []
    for section, body in split_sections(markdown):
        for piece in _split_long(body):
            chunks.append((section, piece))
    return chunks


def retrieve(db: Session, question: str, top_k: int, document_ids=None) -> list[tuple[Chunk, float]]:
    query = db.query(Chunk).join(Document).filter(Document.status != "descartado")
    if document_ids:
        query = query.filter(Chunk.document_id.in_(document_ids))
    chunks = query.all()
    if not chunks:
        return []

    tokens = tokenize(question)
    if not tokens:
        return []

    counters = [Counter(tokenize(chunk.content)) for chunk in chunks]
    document_frequency: Counter = Counter()
    for counter in counters:
        document_frequency.update(set(counter))
    total = len(chunks)

    normalized_question = _normalize(question).strip()
    scored: list[tuple[Chunk, float]] = []
    for chunk, counter in zip(chunks, counters):
        score = 0.0
        for token in tokens:
            frequency = counter.get(token, 0)
            if frequency:
                idf = math.log(1 + total / (1 + document_frequency[token]))
                score += (1 + math.log(frequency)) * idf
        if score == 0:
            continue
        score /= math.sqrt(sum(counter.values()) + 1)
        if len(normalized_question) > 8 and normalized_question in _normalize(chunk.content):
            score += 2.0
        scored.append((chunk, score))

    scored.sort(key=lambda item: item[1], reverse=True)
    return scored[:top_k]


def _build_sources(items: list[tuple[Chunk, float]]) -> list[Source]:
    sources: list[Source] = []
    for index, (chunk, _score) in enumerate(items, start=1):
        content = " ".join(chunk.content.split())
        quote = content[:420] + ("…" if len(content) > 420 else "")
        sources.append(
            Source(
                n=index,
                document_id=chunk.document.id,
                name=chunk.document.name,
                ext=chunk.document.ext,
                section=chunk.section,
                quote=quote,
                ocr_warning=(chunk.document.ocr_pages or 0) > 0,
            )
        )
    return sources


def _extractive_answer(sources: list[Source]) -> str:
    first = sources[0]
    lines = [
        "**Modo extractivo** (sin modelo de lenguaje configurado). Este es el fragmento "
        "más relevante que encontré:",
        "",
        f"> {first.quote}",
        "",
        f"— *{first.name}*, sección «{first.section}» [{first.n}]",
    ]
    if len(sources) > 1:
        others = ", ".join(f"«{s.name}» [{s.n}]" for s in sources[1:])
        lines += ["", f"También puedes revisar: {others}."]
    return "\n".join(lines)


def _llm_answer(question: str, sources: list[Source]) -> str | None:
    if not (settings.llm_base_url and settings.llm_model):
        return None
    import httpx

    sources_block = "\n\n".join(
        f"[{s.n}] {s.name} — {s.section}\n{s.quote}" for s in sources
    )
    system = (
        "Eres el asistente documental de Archivo Central. Respondes en español, de forma "
        "clara y breve, basándote ÚNICAMENTE en las fuentes numeradas. Cita cada afirmación "
        "con [n]. Si las fuentes no alcanzan para responder, dilo explícitamente y no inventes."
    )
    user = f"Pregunta: {question}\n\nFuentes:\n{sources_block}"
    headers = {"Content-Type": "application/json"}
    if settings.llm_api_key:
        headers["Authorization"] = f"Bearer {settings.llm_api_key}"
    payload = {
        "model": settings.llm_model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "temperature": 0.2,
    }
    url = settings.llm_base_url.rstrip("/") + "/chat/completions"
    try:
        response = httpx.post(url, json=payload, headers=headers, timeout=60)
        response.raise_for_status()
        data = response.json()
        answer = data["choices"][0]["message"]["content"].strip()
        return answer or None
    except Exception:
        return None


def answer_question(
    db: Session, question: str, top_k: int = 5, document_ids=None
) -> AskResponse:
    items = retrieve(db, question, top_k, document_ids)
    if not items:
        return AskResponse(
            question=question,
            answer=(
                "No encontré documentos con contenido relacionado con tu pregunta. "
                "Sube el documento correspondiente o prueba con otras palabras clave."
            ),
            mode="sin-resultados",
            sources=[],
        )

    sources = _build_sources(items)
    answer = _llm_answer(question, sources)
    mode = "llm"
    if not answer:
        answer = _extractive_answer(sources)
        mode = "extractivo"
    return AskResponse(question=question, answer=answer, mode=mode, sources=sources)
