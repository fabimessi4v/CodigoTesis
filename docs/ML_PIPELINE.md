# ML Pipeline — Modelado y Análisis Semántico

Módulo de modelado no supervisado y análisis semántico del proyecto de titulación:

> **"Método computacional basado en procesamiento de lenguaje natural para analizar
> la alineación curricular de Ingeniería Informática en Chile con estándares ACM/IEEE
> y necesidades de la industria"**
> Autor: Fabián Ibarra Norambuena — Universidad de Santiago de Chile.

El pipeline proyecta los objetos curriculares (asignaturas, perfiles de egreso,
Knowledge Areas ACM y ofertas laborales) a un espacio vectorial latente mediante
Sentence-BERT, agrupa las asignaturas con una estrategia tripartita (K-Means,
jerárquico y HDBSCAN) y cuantifica la alineación semántica entre mallas, estándar
y mercado laboral.

---

## 1. Ubicación en el repositorio

El paquete vive en `src/ml_pipeline/`, en línea con el resto de las capas del
proyecto (`src/database`, `src/etl`, `src/labor_market`, `src/visualization`):

```
src/ml_pipeline/
├── __init__.py        # Exporta los submódulos del paquete
├── config.py          # Hiperparámetros y rutas (delegadas en config/settings.py)
├── data_loader.py     # Acceso a datos: lee el corpus desde SQLite
├── embeddings.py      # Embeddings SBERT multilingües (GPU/CPU) + troceo de textos largos
├── clustering.py      # K-Means, Jerárquico, HDBSCAN + métricas y UMAP
├── similarity.py      # Coseno, cobertura y brecha semántica
├── coverage_metrics.py # Asignación por asignatura, calibración y cobertura (CHG-01)
├── visualization.py   # Figuras PNG a partir de los artefactos de output/
└── main.py            # Orquestación completa del pipeline
```

Flujo de datos de alto nivel:

```
data/processed/tesis_curricular.db
   │  data_loader.py
   ▼
DataFrames (asignaturas, perfiles, taxonomía ACM, ofertas)
   │  embeddings.py  → SentenceTransformer (paraphrase-multilingual-mpnet-base-v2)
   ▼
Embeddings L2-normalizados (R^768)
   ├── clustering.py       → K-Means / Jerárquico / HDBSCAN + UMAP + evaluación
   ├── similarity.py       → matrices de coseno y brecha semántica
   └── coverage_metrics.py → asignación por asignatura + calibración + cobertura
   ▼
output/ml_pipeline/ (npy, csv, json)  ──▶  visualization.py  ──▶  output/ml_pipeline/figures/*.png
```

---

## 2. Etapas del pipeline (`main.py`)

| Etapa | Descripción |
| :--- | :--- |
| **[1/5] Carga** | Lee las 4 tablas del corpus desde SQLite (`data_loader.py`). |
| **[2/5] Embeddings** | Codifica asignaturas, perfiles, KAs ACM y ofertas con SBERT en GPU. Los textos largos se trocean en `MAX_CHUNK_TOKENS` y se promedian. |
| **[3/5] Clustering** | Barre `k` (Silhouette/Davies-Bouldin), entrena K-Means con el mejor `k`, agrupamiento jerárquico (Ward) y HDBSCAN. |
| **[4/5] Evaluación** | Métricas intrínsecas (Silhouette, DB), externas (ARI, NMI, Pureza), estabilidad por bootstrap y proyección UMAP 2D. |
| **[5/5] Cobertura** | Asignación de cada asignatura a su área más similar, calibración del umbral sobre la etiqueta, cobertura por programa (automática vs. etiqueta) y cobertura de ofertas asignatura por asignatura. |
| **[Exportación]** | CSV de resultados, búsqueda de `k`, resumen JSON y `dashboard_data.json`. |

---

## 3. Requisitos

- Python **3.11+** (el proyecto se desarrolló con 3.11).
- Dependencias de modelado declaradas en `requirements.txt` (sección "Pipeline de
  modelado y análisis semántico").
- GPU NVIDIA opcional: se usa CUDA si está disponible; si no, cae automáticamente
  a CPU (`config.DEVICE`).

Dependencias principales:

```
torch, sentence-transformers, scikit-learn, umap-learn, hdbscan,
scipy, pandas, numpy, matplotlib, seaborn
```

> Si no se dispone de GPU, instalar la variante CPU de `torch` desde el índice
> oficial de PyTorch.

---

## 4. Instalación

Desde la raíz del repositorio:

```bash
pip install -r requirements.txt
```

> Requisito previo de datos: el pipeline lee `data/processed/tesis_curricular.db`
> (ruta resuelta automáticamente por `config/settings.py`). Si no existe,
> regenerarla con `python3 scripts/run_etl.py`.

---

## 5. Ejecución

### 5.1 Pipeline completo (modelado + métricas)

```bash
python3 scripts/run_ml_pipeline.py
```

Equivale a `python3 -m src.ml_pipeline.main` desde la raíz del repositorio.

Genera en `output/ml_pipeline/`:

| Archivo | Contenido |
| :--- | :--- |
| `embeddings_*.npy` | Vectores de asignaturas, perfiles, ACM y ofertas. |
| `similitud_asignaturas_acm.npy` | Matriz de coseno asignaturas × KAs ACM. |
| `similitud_asignaturas_linkedin.npy` | Matriz de coseno asignaturas × ofertas. |
| `clustering_resultados.csv` | Etiquetas por asignatura, área ACM asignada, acierto y coordenadas UMAP. |
| `kmeans_busqueda_k.csv` | Silhouette y Davies-Bouldin por cada `k` evaluado. |
| `resumen_evaluacion.json` | Métricas de clustering, asignación, calibración y cobertura completas. |
| `dashboard_data.json` | Consolidado para el dashboard interactivo. |
| `taxonomia_codigos.json` | Orden de las columnas de los embeddings ACM (reproducibilidad). |
| `ofertas_ids.json` | Orden de las columnas de los embeddings de ofertas. |

### 5.2 Generar visualizaciones

```bash
python3 scripts/run_ml_pipeline.py --visualize
```

Equivale a `python3 -m src.ml_pipeline.main` seguido de
`python3 -m src.ml_pipeline.visualization`.

Genera en `output/ml_pipeline/figures/`:

- `umap_clusters.png` — proyección UMAP con los 4 etiquetados.
- `kmeans_seleccion_k.png` — curva de selección de `k`.
- `dendrograma_jerarquico.png` — dendrograma Ward.
- `silueta_kmeans.png` — diagrama de silueta.
- `heatmap_malla_acm.png` — número de asignaturas por área ACM (asignación automática).
- `heatmap_malla_sector.png` — similitud malla × sector laboral.
- `heatmap_malla_rol.png` — similitud malla × rol laboral.
- `cobertura_por_programa.png` — cobertura ACM automática vs. etiqueta y ofertas LinkedIn.

---

## 6. Configuración (`src/ml_pipeline/config.py`)

Todos los parámetros son constantes del módulo y pueden sobrescribirse importándolo.
Las rutas se delegan en `config/settings.py` para mantener una única fuente de verdad.

| Grupo | Clave | Valor por defecto | Significado |
| :--- | :--- | :--- | :--- |
| Rutas | `DB_PATH` | `data/processed/tesis_curricular.db` | SQLite de entrada (desde `config/settings.py`). |
| | `OUTPUT_DIR` | `output/ml_pipeline` | Directorio de artefactos (`ML_OUTPUT_DIR`). |
| Modelo | `MODEL_NAME` | `paraphrase-multilingual-mpnet-base-v2` | Sentence-BERT multilingüe. |
| | `DEVICE` | `"cuda"` | `"cuda"` o `"cpu"` (fallback automático). |
| | `MAX_CHUNK_TOKENS` | `128` | Ventana de troceo para textos largos. |
| Clustering | `KMEANS_K_RANGE` | `range(5, 31)` | Rango de barrido de `k`. |
| | `HIER_LINKAGE` | `"ward"` | Linkage del jerárquico. |
| | `HDBSCAN_MIN_CLUSTER_SIZE` | `5` | Tamaño mínimo de clúster. |
| UMAP | `UMAP_N_COMPONENTS` | `2` | Dimensionalidad de la proyección. |
| Cobertura | `AREA_MIN_ASIG` | `2` | Mínimo de asignaturas para considerar cubierta un área. |
| | `AREA_MIN_ASIG_GRID` | `(1, 2, 3)` | Valores de mínimo evaluados en el análisis de sensibilidad. |
| | `OFFER_MIN_ASIG` | `1` | Mínimo de asignaturas para cubrir un aviso laboral. |
| | `THRESHOLD_MIN/MAX/STEP` | `0.30 / 0.95 / 0.01` | Malla de umbrales para calibrar sobre la etiqueta. |
| | `COVERAGE_METRIC` | `"macro_f1"` | Métrica objetivo al elegir el umbral. |
| | `COSINE_THRESHOLD` | `0.60` | Umbral fijo legado (ya no se usa para cobertura). |
| Bootstrap | `BOOTSTRAP_ITERS` | `100` | Iteraciones de estabilidad. |

---

## 7. Fuente de datos (esquema SQLite)

Definido en `src/database/schema.sql` (5 entidades, integridad referencial activa).
Ver también [`DATA_DICTIONARY.md`](DATA_DICTIONARY.md):

| Tabla | Registros | Uso en el pipeline |
| :--- | :---: | :--- |
| `taxonomia_acm` | 23 | Áreas de conocimiento ACM/IEEE-CS (embedding de referencia). |
| `universidades` | 15 | Instituciones catalogadas. |
| `programas` | 16 | Perfiles de egreso oficiales. |
| `asignaturas` | 746 | Unidad de análisis con *ground truth* ACM. |
| `ofertas_laborales` | 200 | Vacantes LinkedIn (TI / No-TI). |

---

## 8. Métricas calculadas

**Intrínsecas (geométricas):** Silhouette y Davies-Bouldin (sobre coseno).

**Externas (vs. ground truth ACM):** ARI (Rand ajustado), NMI (información mutua
normalizada) y Pureza.

**Estabilidad:** ARI medio entre pares de submuestras bootstrap de K-Means.

**Asignación y cobertura por asignatura (CHG-01):**
- **Asignación top-1:** cada asignatura se asigna al área ACM más similar.
  Se evalúa contra la etiqueta manual con **exactitud**, **F1 macro** y
  **F1 weighted**.
- **Calibración del umbral:** se barre `THRESHOLD_MIN..MAX` y se elige el umbral
  que maximiza `COVERAGE_METRIC` (F1 macro de la asignación múltiple) sobre los
  mismos datos etiquetados. Sustituye al umbral fijo `0.60`.
- **Cobertura por programa:** un área se considera cubierta si el programa tiene
  al menos `AREA_MIN_ASIG` asignaturas asignadas a ella. Se reporta:
  - `area_coverage_rate` (áreas cubiertas / 23),
  - `course_coverage_rate` (fracción de asignaturas en áreas cubiertas; **no es
    múltiplo de 1/23**),
  - cobertura automática vs. **cobertura derivada de la etiqueta** (Jaccard, F1
    de conjuntos de áreas y error absoluto).
- **Sensibilidad:** la cobertura se recalcula para `AREA_MIN_ASIG_GRID`
  (`1, 2, 3`) para reportar robustez frente a la elección del mínimo.
- **Cobertura de ofertas:** cada asignatura se compara contra **cada aviso**
  (nunca contra el promedio de la malla). Un aviso se cubre si al menos
  `OFFER_MIN_ASIG` asignaturas alcanzan `cos ≥ umbral`. Se reporta
  `offer_coverage_rate`, `course_match_rate` (no múltiplo de 1/200) y la mejor
  similitud media.

**Alineación complementaria:**
- Brecha semántica: `1 − cos(θ)`.
- Coseno malla-perfil: alineación del vector promedio de la malla con su perfil
  de egreso (métrica auxiliar; el perfil es un único texto).

---

## 9. Notas

- Los embeddings se guardan en `output/ml_pipeline/` como `.npy`; re-ejecutar
  `run_ml_pipeline.py` los regenera (la primera vez descarga/usa el modelo en
  caché de Hugging Face).
- Los cargadores de `data_loader.py` usan `ORDER BY` explícito y el pipeline
  exporta `taxonomia_codigos.json` / `ofertas_ids.json`, de modo que el orden de
  las columnas de los embeddings es reproducible (antes el orden implícito de
  SQLite podía corromper la alineación etiqueta ↔ área).
- `hdbscan` y `umap-learn` son opcionales: si faltan, el pipeline imprime un aviso
  y continúa (los módulos `clustering.py` y `visualization.py` lo detectan con
  `try/except ImportError`).
- El número de clústeres del jerárquico se fija en `n_gt` (cantidad de clases del
  *ground truth* ACM).
