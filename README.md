# Archivo Central

Archivo digital de documentos con **FastAPI**: subes un archivo, se extrae el texto, se
convierte a Markdown, se clasifica y se archiva el original. Después lo consultas desde la
interfaz o preguntándole al asistente, que responde **con citas verificables** a los
documentos de donde salió cada afirmación.

Es la versión funcional del prototipo de interfaz "Archivo Central": mismo lenguaje visual
(tema oscuro/claro, color principal configurable) pero con los datos viniendo de la API y
no de un objeto `DEMO` incrustado.

## Qué incluye

| Área | Estado |
|---|---|
| Subida de PDF, DOCX, XLSX, TXT/MD y escaneos (PNG/JPG/TIFF/BMP) | ✅ |
| Originales en disco con estructura de archivo (área/serie/año + fecha y hash) | ✅ |
| Base de datos SQLite (por defecto) o PostgreSQL vía `DATABASE_URL` | ✅ |
| Extracción de texto + OCR con Tesseract para páginas escaneadas | ✅ |
| Conversión a Markdown por páginas/secciones | ✅ |
| Clasificación automática (tipo, carpeta, confianza, etiquetas) | ✅ (reglas) |
| Revisión manual: aceptar, descartar, volver a escanear | ✅ |
| Biblioteca con búsqueda, filtros y detalle | ✅ |
| Búsqueda avanzada (texto, tipo, formato, estado, autor, fechas, orden) | ✅ |
| Asistente con fuentes citadas y salto a la cita | ✅ |
| Respuesta redactada por LLM | ⚙️ opcional (compatible OpenAI) |
| Autenticación y permisos por usuario | ❌ pendiente |
| Versiones de un mismo documento | ❌ pendiente |

## Requisitos

- Python 3.11 o superior.
- Opcional: [Tesseract OCR](https://tesseract-ocr.github.io/) para leer escaneos e imágenes.
  - Debian/Ubuntu: `sudo apt install tesseract-ocr tesseract-ocr-spa`
  - macOS: `brew install tesseract tesseract-lang`
  - Si no está instalado, la app sigue funcionando: el documento queda "Por clasificar" y se
    indica que no se pudo leer.

## Puesta en marcha

### 1. Crear el entorno virtual

El proyecto usa su propio entorno virtual en `venv/` para no mezclar sus dependencias con
las de Python del sistema. Se crea una sola vez:

```bash
cd /home/hugo/dev/fastapi/documec
python3 -m venv venv
```

> En Windows, crea el entorno con `py -3 -m venv venv`.

Se activa en cada terminal en la que vayas a trabajar:

```bash
source venv/bin/activate           # Linux / macOS
venv\Scripts\Activate.ps1          # Windows PowerShell
venv\Scripts\activate.bat          # Windows CMD
```

Con el entorno activo (el prompt suele mostrar `(venv)`) instala las dependencias:

```bash
python -m pip install --upgrade pip
pip install -r requirements.txt
```

Para salir del entorno: `deactivate`.

> Si prefieres no activarlo, usa los ejecutables directos del entorno:
> `venv/bin/python` y `venv/bin/uvicorn` en Linux/macOS, o
> `venv\Scripts\python.exe` y `venv\Scripts\uvicorn.exe` en Windows.
> En VS Code, selecciona `venv/bin/python` como intérprete del proyecto.

### 2. Configuración

```bash
cp .env.example .env
```

Edita `.env` para elegir el motor de base de datos (SQLite por defecto o PostgreSQL) y
ajustar el OCR. Si no creas el `.env`, la app usa SQLite en `storage/archivo.db`.
Ver [Motor de base de datos](#motor-de-base-de-datos).

#### Contenido de `.env`, campo por campo

Un `.env` válido para PostgreSQL local se ve así:

```env
# 1. Credenciales separadas
DB_USER=postgres
DB_PASS=TU_PASSWORD
DB_HOST=localhost
DB_PORT=5432
DB_NAME=documec

# 2. Unión de la cadena de conexión
DATABASE_URL=postgresql://${DB_USER}:${DB_PASS}@${DB_HOST}:${DB_PORT}/${DB_NAME}

# --- OCR ---
OCR_ENABLED=true
OCR_LANG=spa+eng

# --- Asistente (opcional) ---
LLM_BASE_URL=
LLM_API_KEY=
LLM_MODEL=
```

| Campo | Para qué sirve | Valor por defecto / ejemplo |
|---|---|---|
| `DB_USER` | Usuario de PostgreSQL. Solo se usa para armar `DATABASE_URL`. | `postgres` |
| `DB_PASS` | Contraseña del usuario. Solo se usa para armar `DATABASE_URL`. | `TU_PASSWORD` |
| `DB_HOST` | Host de PostgreSQL. | `localhost` |
| `DB_PORT` | Puerto de PostgreSQL. | `5432` |
| `DB_NAME` | Nombre de la base de datos. | `documec` |
| `DATABASE_URL` | Cadena de conexión final. Admite referencias `${VARIABLE}` a las variables de arriba. Si se omite, se usa SQLite. | `postgresql://${DB_USER}:${DB_PASS}@${DB_HOST}:${DB_PORT}/${DB_NAME}` |
| `MAX_UPLOAD_MB` | Tamaño máximo permitido por archivo, en MB. | `50` |
| `OCR_ENABLED` | Activa la lectura OCR (Tesseract) de imágenes y páginas de PDF sin texto. Con `false`, esos documentos quedan sin texto y "Por clasificar". | `true` |
| `OCR_LANG` | Idiomas de Tesseract, separados por `+`. Debe estar instalado el paquete de idioma (`tesseract --list-langs`). | `spa+eng` |
| `LLM_BASE_URL` | URL base de un endpoint compatible con OpenAI, sin `/chat/completions` (la app lo añade). Vacío = modo extractivo. | `http://localhost:11434/v1` |
| `LLM_API_KEY` | Clave que se envía como `Authorization: Bearer …`. Puede quedar vacía en endpoints locales. | `""` |
| `LLM_MODEL` | Nombre del modelo. Hace falta junto con `LLM_BASE_URL` para activar las respuestas redactadas. | `llama3.1` |

Notas:

- Las líneas que empiezan con `#` están comentadas: no se leen. Las líneas vacías como
  `LLM_BASE_URL=` sí se leen y significan "sin valor".
- Las referencias `${DB_USER}`, `${DB_PASS}`, etc. se sustituyen por los valores definidos en
  el mismo `.env`. Las variables `DB_*` no las usa la app directamente: solo sirven para
  construir `DATABASE_URL`.
- La cadena puede escribirse como `postgresql://...` o `postgresql+psycopg://...`: la app
  usa psycopg 3 y adapta el driver automáticamente.
- Si la contraseña tiene caracteres especiales de URL (`@`, `:`, `/`, `#`, `%`), hay que
  escribirlos codificados (`@` → `%40`, `:` → `%3A`, etc.).
- Los valores van **sin comillas** y los booleanos en minúscula (`true` / `false`).
- Inicia `uvicorn` desde la raíz del proyecto para que se lea este `.env`. Si lo editas con el
  servidor levantado, reinícialo (el `--reload` no vigila el `.env`).
- `.env` está en `.gitignore`: no lo subas a Git. Usa `.env.example` como plantilla sin
  contraseñas reales.

### 3. Ejecutar en desarrollo

```bash
uvicorn app.main:app --reload
```

- `--reload` reinicia el servidor automáticamente al guardar cambios en el código Python;
  es solo para desarrollo, no lo uses en producción.
- Abre <http://127.0.0.1:8000> y la interfaz; la documentación interactiva de la API está en
  <http://127.0.0.1:8000/docs>.
- Detén el servidor con `Ctrl+C`.
- Otro puerto: `uvicorn app.main:app --reload --port 8001`.
- Para entrar desde el celular u otro equipo de la red: `--host 0.0.0.0` y abre
  `http://<tu-ip>:8000`.
- Los cambios en `app/templates/*.html`, `app/static/css/styles.css` y `app/static/js/app.js`
  se ven al recargar la página; los cambios en Python los aplica `--reload`.

### Documentos de ejemplo

Con el servidor levantado, abre otra terminal, activa el entorno virtual y ejecuta:

```bash
python scripts/seed_demo.py
```

Genera y sube una factura, una política de vacaciones, un acta, un manual y un escaneo PNG
(para probar OCR).

## Dónde se guardan los archivos

Los originales no se guardan todos juntos: se archivan replicando la misma ruta lógica que
se ve en la interfaz, con la convención
`área/serie/año/AAAA-MM-DD_nombre__sha8.ext`:

```
storage/
├── archivo/
│   ├── legal/contratos/2026/2026-10-23_Contrato_proveedor__1f2e3d4c.pdf
│   ├── finanzas/facturas/2026/2026-10-22_Factura_0456__a1b2c3d4.pdf
│   ├── rrhh/politicas/2026-10-20_Politica_vacaciones__9c8b7a6d.pdf
│   ├── direccion/actas/2026/2026-10-17_Acta_reunion_directiva__5e4d3c2b.pdf
│   ├── compras/
│   ├── _por-clasificar/     # pendientes de revisión manual
│   └── _descartados/        # descartes lógicos, conservados para auditoría
├── incoming/                # temporal mientras se extrae y clasifica
└── archivo.db               # SQLite (si no se usa PostgreSQL)
```

- El nombre del fichero incluye la fecha de ingreso y los 8 primeros caracteres del
  SHA-256; la base de datos guarda la ruta relativa (`storage_path`), el SHA-256 completo y
  el resto de metadatos.
- Al aceptar una carpeta en la revisión, el archivo se **mueve** físicamente a esa carpeta.
- Al descartar, el archivo pasa a `_descartados/` y la fila queda con estado `descartado`.
- La subida escribe primero en `incoming/` para extraer texto y clasificar; después mueve el
  original a su carpeta definitiva.
- Los originales de versiones anteriores (en `storage/originals/`) se migran automáticamente
  a esta estructura al arrancar.
- El año de las carpetas (`contratos/2026/`) se toma del año en curso al clasificar.

## Motor de base de datos

Se usa SQLAlchemy, así que el motor se cambia con una variable de entorno. Por defecto es
**SQLite** (`storage/archivo.db`): cero instalación y suficiente para uso local o un equipo
pequeño. Para varios usuarios concurrentes o más volumen conviene **PostgreSQL**, que ya
viene preparado:

```bash
docker compose up -d          # PostgreSQL 16 en localhost:5433
```

```env
# .env (PostgreSQL del docker-compose, puerto 5433)
DB_USER=documec
DB_PASS=documec
DB_HOST=localhost
DB_PORT=5433
DB_NAME=documec
DATABASE_URL=postgresql://${DB_USER}:${DB_PASS}@${DB_HOST}:${DB_PORT}/${DB_NAME}
```

```bash
venv/bin/uvicorn app.main:app --reload
```

Las tablas se crean solas al iniciar. No hay Alembic todavía: si en el futuro cambia el
esquema, añade migraciones. Cambiar de motor no convierte los datos de SQLite a PostgreSQL
automáticamente; los archivos en disco sí son los mismos en ambos casos.

## Cómo funciona una subida

1. `POST /api/documents` valida formato y tamaño (50 MB por defecto) y calcula el SHA-256.
   Si ya existe un documento no descartado con el mismo hash, devuelve el existente.
2. El original se guarda primero en `storage/incoming/`; tras clasificarlo se mueve a
   `storage/archivo/<área>/<serie>/<año>/` con el nombre `AAAA-MM-DD_nombre__sha8.ext`.
3. `app/services/extract.py` extrae texto: PDF con PyMuPDF, DOCX con python-docx, XLSX con
   openpyxl, imágenes con Tesseract; las páginas de PDF sin texto suficiente se pasan por OCR.
4. El texto se convierte a Markdown con un encabezado por página/sección.
5. `app/services/classify.py` detecta el tipo, la carpeta, la confianza y las etiquetas.
   Si la confianza es menor a 60 o no hay texto, el documento queda "Por clasificar".
6. El Markdown se fragmenta en `chunks` para que el asistente pueda recuperarlos y citarlos.
7. Queda registrado en SQLite y visible en la Biblioteca.

## Estructura

```
app/
  main.py              # FastAPI, CORS, render de plantillas y montaje de /static
  config.py            # ajustes (variables de entorno / .env)
  database.py          # engine, sesión y creación de tablas
  models.py            # Document, Chunk
  schemas.py           # modelos Pydantic de entrada/salida
  routers/
    documents.py       # subida, listado, descarga, Markdown, clasificación
    ask.py             # POST /api/ask
  services/
    storage.py         # estructura de archivo en disco: guardar, mover, migrar
    extract.py         # extracción de texto y render a Markdown
    classify.py        # clasificación por reglas
    qa.py              # chunking, recuperación y respuesta con citas
  templates/
    base.html          # esqueleto HTML común (head, CSS y bloques de Jinja2)
    index.html         # interfaz (extiende base.html)
  static/
    css/styles.css     # estilos
    js/app.js          # lógica de la interfaz (consume la API)
scripts/seed_demo.py   # datos de ejemplo
storage/               # base SQLite y originales (ignorado por git)
```

### Frontend: plantillas y assets

- `app/templates/base.html` define el `<head>`, la hoja de estilos y los bloques
  `content` / `scripts` que usan las páginas.
- `app/templates/index.html` extiende `base.html` y define el marcado de la interfaz
  (sidebar, topbar y el contenedor `#view` que el JavaScript va llenando).
- `app/static/css/styles.css` contiene todos los estilos.
- `app/static/js/app.js` contiene toda la lógica: navegación entre vistas, subida,
  biblioteca, búsqueda, revisión, asistente y configuración.
- FastAPI renderiza `/` con `Jinja2Templates` y sirve los assets bajo `/static`.
  No hay paso de build: se editan los archivos y se recarga el navegador.

## API

| Método | Ruta | Descripción |
|---|---|---|
| `GET` | `/api/health` | Estado del servicio |
| `POST` | `/api/documents` | Subir un archivo (`multipart/form-data`: `file`, `uploaded_by`) |
| `GET` | `/api/documents` | Listar; query: `q`, `type`, `ext`, `status`, `by`, `date_from`, `date_to`, `sort`, `limit`, `offset` |
| `GET` | `/api/documents/{id}` | Detalle |
| `GET` | `/api/documents/{id}/markdown` | Markdown convertido |
| `GET` | `/api/documents/{id}/download` | Original archivado |
| `PATCH` | `/api/documents/{id}/classify` | `{"action":"aceptar"\|"descartar"\|"reescanear", "folder": "...", "type": "...", "tags": [...]}` |
| `DELETE` | `/api/documents/{id}` | Descarta el documento |
| `POST` | `/api/ask` | `{"question": "...", "top_k": 5}` → respuesta + fuentes |
| `GET` | `/api/meta` | Tipos, formatos, autores, carpetas y conteos por estado |

Ejemplo de pregunta:

```bash
curl -s -X POST http://127.0.0.1:8000/api/ask \
  -H 'Content-Type: application/json' \
  -d '{"question":"¿Cuántos días de vacaciones corresponden con 6 años de antigüedad?"}'
```

## Asistente: modo extractivo vs LLM

Sin configuración, `/api/ask` funciona en **modo extractivo**: recupera los fragmentos más
relevantes (TF-IDF simple sobre los `chunks`), devuelve el mejor como cita y lista las
fuentes. Es honesto y sirve de línea base.

Para respuestas redactadas, configura en `.env` un endpoint compatible con OpenAI
(Ollama, vLLM, OpenAI, etc.):

```env
LLM_BASE_URL=http://localhost:11434/v1
LLM_API_KEY=
LLM_MODEL=llama3.1
```

La respuesta sigue citando con `[n]` y las fuentes se muestran debajo. El prompt instruye al
modelo a no inventar y a decir cuándo las fuentes no alcanzan. Si el LLM falla, se cae al
modo extractivo sin romper la petición.

## Decisiones y límites

- **Clasificación por reglas** en lugar de LLM: determinista, explicable y sin costo. Al ser
  las reglas una función aislada, se puede cambiar por un LLM más adelante sin tocar los
  routers.
- **Recuperación por palabra clave (TF-IDF)** y no embeddings: evita dependencias pesadas y
  servicios externos. Para corpus grandes conviene reemplazar `qa.retrieve` por búsqueda
  vectorial; la interfaz de `sources` no cambia.
- **Sin autenticación** en el MVP: la subida acepta `uploaded_by` como texto. El original
  nunca se expone fuera de `/api/documents/{id}/download`.
- **El OCR reduce la confianza** (máximo 70) y marca la fuente en la interfaz para que se
  verifique contra el original.
- **Los descartes son lógicos**: el documento queda con estado `descartado` y sigue en disco
  para auditoría; se puede añadir purga si es requisito.
- La base SQLite y los archivos viven en `storage/`; no se versionan.

## Próximos pasos sugeridos

1. Autenticación (JWT o sesión) y permisos por carpeta/usuario.
2. Embeddings + búsqueda vectorial para preguntas con vocabulario distinto al del documento.
3. Versionado de documentos (mismo nombre, nuevo hash) y línea de tiempo.
4. Clasificación asistida por LLM como alternativa a las reglas (con revisión humana).
5. Procesamiento en segundo plano (Cola/BackgroundTasks) para archivos grandes.
