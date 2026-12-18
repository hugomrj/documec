from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .config import settings
from .database import SessionLocal, init_db
from .routers import ask, documents
from .services.storage import migrate_legacy

STATIC_DIR = Path(__file__).resolve().parent / "static"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    with SessionLocal() as db:
        migrate_legacy(db)
    yield


app = FastAPI(
    title=settings.app_name,
    description="Archivo digital: sube documentos, se convierten a Markdown y se consultan con citas.",
    version="0.2.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(documents.router)
app.include_router(ask.router)


@app.get("/api/health", tags=["sistema"])
def health():
    return {
        "status": "ok",
        "app": settings.app_name,
        "ocr": settings.ocr_enabled,
        "database": settings.sqlalchemy_database_url.split("://", 1)[0],
    }


if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/", include_in_schema=False)
def index():
    html = STATIC_DIR / "index.html"
    if html.exists():
        return FileResponse(html)
    return {"message": "Frontend no encontrado. Abre /docs para usar la API."}
