# AGENTS.md

Guía para agentes de IA (y personas) que trabajen en este repositorio.

## Proyecto

**Archivo Central** es un archivo digital de documentos:

- Se suben PDF, DOCX, XLSX, TXT/MD e imágenes (PNG/JPG/TIFF/BMP).
- Se extrae el texto (con OCR si hace falta), se convierte a Markdown, se clasifica y se
  archiva el original.
- Se consulta desde una interfaz web y desde un asistente que responde citando los
  fragmentos de los documentos usados.

Stack: FastAPI, SQLAlchemy 2, Pydantic v2, Jinja2, PostgreSQL (o SQLite), PyMuPDF,
python-docx, openpyxl y Tesseract (pytesseract). El frontend es HTML + CSS + JavaScript
vanilla, sin framework ni paso de build.

## Cómo ejecutar

```bash
# Entorno virtual (se crea una vez)
python3 -m venv venv
source venv/bin/activate

# Dependencias
pip install -r requirements.txt

# Configuración (no versionar .env)
cp .env.example .env

# Desarrollo
uvicorn app.main:app --reload
```

- Interfaz: <http://127.0.0.1:8000> · Documentación de la API: `/docs`.
- Documentos de ejemplo (con el servidor levantado): `python scripts/seed_demo.py`.
- PostgreSQL opcional incluido: `docker compose up -d` (puerto 5433, user/pass/db
  `documec`). SQLite es el comportamiento por defecto si no se define `DATABASE_URL`.

## Configuración (.env)

No hay contraseñas reales en el repositorio. El `.env` local está en `.gitignore`; nunca
lo agregues a Git ni copies sus valores a documentación o código.

Formato de base de datos:

```env
DB_USER=postgres
DB_PASS=TU_PASSWORD
DB_HOST=localhost
DB_PORT=5432
DB_NAME=documec
DATABASE_URL=postgresql://${DB_USER}:${DB_PASS}@${DB_HOST}:${DB_PORT}/${DB_NAME}
```

- `pydantic-settings` expande las referencias `${VAR}` del `.env`.
- `app/config.py` expone `settings.sqlalchemy_database_url`, que convierte
  `postgresql://` / `postgres://` a `postgresql+psycopg://` (se usa psycopg 3). Usa
  siempre esa propiedad al crear conexiones; no uses `settings.database_url` directo.
- Otras variables: `MAX_UPLOAD_MB`, `OCR_ENABLED`, `OCR_LANG`, `LLM_BASE_URL`,
  `LLM_API_KEY`, `LLM_MODEL`. Están documentadas campo por campo en el README.
- Al cambiar `.env` hay que reiniciar el servidor: `--reload` solo vigila archivos Python.

## Estructura

```
app/
├── main.py                  # FastAPI: CORS, plantillas, /static, /api/health
├── config.py                # Settings y URL de SQLAlchemy
├── database.py              # engine, sesión, create_all y migración mínima de columna
├── models.py                # Document, Chunk
├── schemas.py               # modelos Pydantic de entrada/salida y doc_to_out()
├── routers/
│   ├── documents.py         # subida, listado, detalle, descarga, MD, clasificación
│   └── ask.py               # POST /api/ask
├── services/
│   ├── storage.py           # estructura física del archivo (guardar, mover, migrar)
│   ├── extract.py           # extracción de texto y render a Markdown
│   ├── classify.py          # clasificación por reglas
│   └── qa.py                # chunking, recuperación TF-IDF y respuesta con citas
├── templates/
│   ├── base.html            # layout común y bloques Jinja2
│   └── index.html           # interfaz (extiende base.html)
└── static/
    ├── css/styles.css       # todos los estilos
    └── js/app.js            # toda la lógica de la interfaz
scripts/seed_demo.py         # sube 5 documentos de ejemplo
storage/                     # archivos originales + BD SQLite (ignorado)
```

## Convenciones y reglas

- **Idioma**: la interfaz, los mensajes de error de la API y la documentación están en
  español. Mantén ese idioma.
- **Frontend sin build**: no agregues frameworks, bundlers ni paso de compilación salvo
  pedido explícito. Todo el CSS va en `app/static/css/styles.css` y todo el JS en
  `app/static/js/app.js`. Evita estilos inline estáticos en plantillas o JS; los únicos
  `style="..."` admitidos son valores dinámicos (por ejemplo, ancho de una barra o color
  de una muestra).
- **Render**: `render()` reconstruye `#view` completo. Usa `esc()` antes de insertar
  texto dinámico en HTML. Los eventos se delegan con `data-action` y `data-bind`;
  agrégalos ahí en lugar de listeners por elemento.
- **Diseño**: tema oscuro/claro con tonos azul-grisáceos neutros y solo tres colores de
  acento: Azul `#2563EB`, Violeta `#7C3AED` y Turquesa `#0E7490`. No agregues más
  muestras ni un selector personalizado sin que lo pidan; mantén el contraste.
- **Plantillas**: `base.html` carga CSS/JS con `url_for('static', ...)`. Los estilos
  compartidos van en `styles.css`; no uses `<style>` embebido.
- **Base de datos**: define modelos en `app/models.py` y schemas en `app/schemas.py`. La
  API serializa documentos con `doc_to_out()`. No hay Alembic todavía; `_ensure_columns()`
  solo cubre el alta de `storage_path`. Si cambia el esquema de forma sustancial, plantea
  una estrategia de migraciones antes de tocar producción.
- **Almacenamiento**: toda operación de archivos pasa por `app/services/storage.py`. El
  original se escribe primero en `storage/incoming/` y, tras clasificar, se mueve a
  `storage/archivo/<área>/<serie>/<año>/AAAA-MM-DD_nombre__sha8.ext`. Las rutas lógicas
  (`/archivo/...`) y físicas se corresponden; no aceptes rutas arbitrarias desde la API.
- **Extracción**: un archivo ilegible no debe tumbar la subida. Si no hay texto (o falta
  Tesseract), el documento queda `clasificar` y se registra el motivo en el historial.
  Un documento con OCR nunca supera 70 % de confianza.
- **Clasificación**: `classify.py` es determinista y basado en reglas; si se reemplaza por
  un LLM, mantén el mismo contrato (`Classification`) y la revisión humana.
- **Asistente**: conserva siempre las fuentes citadas y el modo extractivo como respaldo
  cuando no hay LLM configurado o falla. No inventes respuestas sin fuentes.
- **Dependencias**: agrega paquetes a `requirements.txt` y verifica que importen.
- **Datos sensibles**: nunca commitees `.env`, `storage/`, `venv/` ni archivos subidos
  por usuarios. `.gitignore` ya los cubre.

## Verificación antes de terminar

```bash
# Sintaxis Python y JavaScript
venv/bin/python -m compileall -q app scripts
node --check app/static/js/app.js

# Servidor y conectividad de la API (con el servidor levantado)
curl http://127.0.0.1:8000/api/health
curl http://127.0.0.1:8000/api/meta
```

- Prueba los flujos afectados contra la API real (subir, listar, consultar, clasificar).
- Para la interfaz no hay suite de tests: valida manualmente o con un DOM headless
  (jsdom no es dependencia del proyecto; no lo agregues solo para eso).
- No hay suite de tests automáticos en el repositorio. Si agregas una, documenta cómo
  ejecutarla aquí.

## Limitaciones conocidas

- No hay autenticación ni permisos por usuario; `uploaded_by` es texto libre.
- No hay versionado de documentos ni migraciones Alembic.
- La recuperación del asistente es TF-IDF por palabras clave, no embeddings.
- El procesamiento de la subida es síncrono; archivos grandes pueden tardar.
