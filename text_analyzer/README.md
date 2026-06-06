# Análisis Documental Jurídico

Sistema de análisis automatizado de expedientes jurídicos en español: tutelas, derechos de petición, oficios y respuestas de empresas de servicios públicos.

---

## Objetivo

Procesar documentos PDF/DOCX/TXT para:
- Extraer texto estructurado por documento, página, bloque, párrafo y oración.
- Detectar fechas absolutas y relativas.
- Encontrar párrafos completos que contengan palabras clave, frases o expresiones jurídicas configurables.
- Comparar versiones de documentos para detectar similitud, cambios y posibles contradicciones.
- Exportar resultados en CSV, Excel y JSON.

---

## Estructura del proyecto

```
text_analyzer/
├── .venv/                    # Entorno virtual (creado por el script de setup)
├── data/
│   ├── input/                # Coloca aquí tus documentos PDF/DOCX/TXT
│   ├── processed/            # JSONs intermedios generados automáticamente
│   ├── exports/              # CSV, Excel y JSON de resultados
│   └── cache/                # Logs y caché de pipeline
├── config/
│   ├── search_terms.json     # Términos de búsqueda (editable por el usuario)
│   └── settings.yaml         # Configuración general del proyecto
├── scripts/
│   ├── setup_env.ps1         # Setup en Windows (PowerShell)
│   ├── setup_env.sh          # Setup en Linux/macOS (bash)
│   ├── download_models.py    # Descarga de modelos NLP
│   └── run_pipeline.py       # Pipeline completo desde la línea de comandos
├── src/
│   ├── core/                 # Configuración, rutas y logging
│   ├── ingestion/            # Carga y normalización de documentos
│   ├── nlp/                  # spaCy, búsqueda de keywords, fechas, NLI
│   ├── analysis/             # Párrafos, cronología, comparación, evidencia
│   ├── export/               # Exportadores CSV, Excel, JSON
│   └── cli/                  # Interfaz de línea de comandos
├── tests/                    # Pruebas unitarias (pytest)
├── requirements.txt
└── README.md
```

---

## Instalación

### Prerrequisitos

- Python 3.10 o superior
- `pip` actualizado

### Windows (PowerShell)

```powershell
# Desde la carpeta text_analyzer/
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\scripts\setup_env.ps1
```

### Linux / macOS

```bash
cd text_analyzer/
chmod +x scripts/setup_env.sh
./scripts/setup_env.sh
```

El script:
1. Crea el entorno virtual `.venv`.
2. Instala `torch` (CPU) y todas las dependencias de `requirements.txt`.
3. Descarga automáticamente los modelos NLP.

---

## Activar el entorno virtual

**Windows:**
```powershell
.\.venv\Scripts\Activate.ps1
```

**Linux / macOS:**
```bash
source .venv/bin/activate
```

---

## Descarga manual de modelos

Si el setup automático falla, descarga los modelos por separado:

```bash
# spaCy (modelo en español, ~560 MB)
python -m spacy download es_core_news_lg

# Sentence-transformers y NLI se descargan automáticamente
# la primera vez que se usan (requiere internet).
python scripts/download_models.py
```

---

## Uso

### Ubicar los documentos

Copia tus archivos PDF, DOCX o TXT en:
```
data/input/
```

### Comandos disponibles

Todos los comandos se ejecutan desde la raíz de `text_analyzer/` con el entorno activado.

#### Pipeline completo (recomendado para empezar)

```bash
python scripts/run_pipeline.py --expediente EXP001
```

Ejecuta en secuencia: ingesta → cronología → comparación → exportación.

#### Comandos individuales

```bash
# Verificar entorno
python -m src.cli.main setup

# Ingestar documentos (procesar + extraer párrafos)
python -m src.cli.main process --expediente EXP001

# Buscar términos en documentos ya procesados
python -m src.cli.main search --expediente EXP001

# Filtrar por tema específico
python -m src.cli.main search --expediente EXP001 --theme tutela

# Construir cronología de fechas
python -m src.cli.main chronology --expediente EXP001

# Comparar documentos (similitud + NLI)
python -m src.cli.main compare --expediente EXP001

# Comparar solo dos documentos específicos
python -m src.cli.main compare --expediente EXP001 --doc-a doc_a --doc-b doc_b

# Exportar resultados
python -m src.cli.main export --expediente EXP001 --format all
python -m src.cli.main export --expediente EXP001 --format csv
```

#### Opciones globales

| Opción | Descripción |
|--------|-------------|
| `--expediente` | ID del expediente (prefijo en archivos de salida) |
| `--ocr` | Activar OCR en docling (desactivado por defecto) |
| `--no-nli` | Omitir clasificación NLI en la comparación |
| `--format` | Formato de exportación: `csv`, `excel`, `json`, `all` |

---

## Configurar términos de búsqueda

Edita el archivo `config/search_terms.json`. La estructura es:

```json
{
  "themes": [
    {
      "name": "nombre_del_tema",
      "priority": "alta",
      "keywords": ["palabra1", "palabra2"],
      "phrases": ["frase exacta a buscar"],
      "regex": ["patrón\\s+regex"],
      "aliases": {"palabra1": ["alias1", "alias2"]},
      "tags": ["etiqueta1"],
      "actors": ["actor específico del tema"],
      "exclusions": ["término que descalifica el párrafo"]
    }
  ],
  "actors": ["lista", "de", "actores", "globales"],
  "exclude_terms": []
}
```

**Campos:**
- `keywords`: Búsqueda por límite de palabra (no coincide dentro de palabras más largas).
- `phrases`: Subcadena exacta (insensible a mayúsculas).
- `regex`: Expresiones regulares estándar de Python.
- `aliases`: Variantes de una palabra clave (útil para acentos o abreviaturas).
- `exclusions`: Si cualquiera de estos términos aparece en el párrafo, el párrafo es descartado.
- `actors`: Actores mencionados en el párrafo son registrados en la columna `actor_mencionado`.

---

## Archivos de salida

Los resultados se guardan en `data/exports/`:

| Archivo | Contenido |
|---------|-----------|
| `{expediente}_evidencia.csv` | Tabla maestra en CSV |
| `{expediente}_evidencia.xlsx` | Tabla maestra en Excel con formato |
| `{expediente}_evidencia.json` | Tabla maestra en JSON |
| `{expediente}_cronologia.csv` | Fechas detectadas ordenadas cronológicamente |
| `{expediente}_cronologia.xlsx` | Cronología en Excel |

### Columnas de la tabla de evidencia

| Columna | Descripción |
|---------|-------------|
| `expediente_id` | ID del expediente |
| `documento` | Nombre del archivo fuente |
| `tipo_documento` | Tipo documental (tutela, oficio, etc.) |
| `fecha_documento` | Fecha del documento si se conoce |
| `pagina` | Número de página |
| `parrafo_id` | ID único del párrafo |
| `tema` | Tema de búsqueda que generó el hallazgo |
| `termino_detectado` | Término específico encontrado |
| `parrafo_completo` | Texto completo del párrafo |
| `fecha_detectada` | Fecha en texto original detectada en el párrafo |
| `fecha_normalizada` | Fecha en formato ISO 8601 |
| `score_similitud` | Similitud semántica (0–1) con otro párrafo |
| `score_nli` | Puntaje del modelo NLI |
| `clasificacion_comparacion` | `similar`, `posible_contradiccion`, `posible_cambio_version`, `neutral` |
| `actor_mencionado` | Actor identificado en el párrafo |
| `observaciones` | Campo libre para anotaciones |

---

## Ejecutar pruebas

```bash
python -m pytest tests/ -v
```

Las pruebas unitarias no requieren modelos NLP descargados (excepto `test_paragraph_extractor.py`, que usa spaCy y se omite automáticamente si el modelo no está disponible).

---

## Stack tecnológico

| Componente | Rol |
|------------|-----|
| **docling** | Parsing estructurado de PDF y DOCX (página → bloque → texto). OCR opcional. |
| **spaCy** `es_core_news_lg` | Segmentación en oraciones, reconocimiento de entidades de tipo DATE. |
| **textacy** | Utilidades de preprocesamiento y extracción de texto complementarias. |
| **dateparser** | Detección y normalización de fechas absolutas y relativas en español. |
| **sentence-transformers** | Similitud semántica entre párrafos mediante embeddings. |
| **transformers** + NLI | Clasificación premise→hypothesis: entailment / contradiction / neutral. |
| **pandas** | Consolidación tabular de todos los resultados y exportación. |
| **openpyxl** | Generación de archivos Excel con formato. |
| **pydantic** | Validación de esquemas de configuración. |
| **orjson** | Serialización JSON rápida con soporte nativo de fechas. |

---

## Módulos opcionales (no instalados por defecto)

### diff-match-patch

Diferencias literales carácter a carácter entre párrafos. Actívalo así:

```bash
pip install diff-match-patch
```

Y en `config/settings.yaml`:
```yaml
optional_modules:
  diff_match_patch_enabled: true
```

### HeidelTime

Tagger temporal más avanzado. Requiere Java. Pendiente de integración.

### OpenSearch

Motor de búsqueda distribuida para indexar los resultados. Pendiente de integración.

---

## Límites del sistema

- **OCR desactivado por defecto.** Si tus PDFs son imagen sin texto embebido, activa `--ocr` o edita `settings.yaml`.
- **Modelos grandes.** `sentence-transformers` (~1 GB) y el modelo NLI se descargan la primera vez y se cachean en `~/.cache/huggingface/`.
- **NLI lenta en CPU.** Para documentos extensos o muchos pares, usa `--no-nli` y confía en la similitud semántica sola.
- **DOCX con macros.** Si `docling` falla en un DOCX, se usa `python-docx` automáticamente como respaldo.
- **Sin Docker ni Java requeridos** en la configuración base.
