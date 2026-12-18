from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from .config import settings
from .database import SessionLocal, init_db
from .routers import ask, documents
from .services.storage import migrate_legacy

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
TEMPLATES_DIR = BASE_DIR / "templates"

templates = Jinja2Templates(directory=TEMPLATES_DIR)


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
def index(request: Request):
    return templates.TemplateResponse(request=request, name="index.html", context={})
