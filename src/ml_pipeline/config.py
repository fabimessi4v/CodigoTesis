"""Configuración central del pipeline de modelado y análisis semántico.

Contiene rutas, hiperparámetros de los algoritmos de agrupamiento y umbrales
de las métricas de alineación semántica. Las rutas de datos y de salida se
delegan en la configuración canónica del repositorio (``config/settings.py``)
para garantizar portabilidad e independencia del directorio de ejecución.

Todas las constantes pueden sobrescribirse desde scripts externos importando
este módulo.
"""

from config.settings import DB_PATH, ML_OUTPUT_DIR

# ---------------------------------------------------------------------------
# Rutas de entrada y salida
# ---------------------------------------------------------------------------
OUTPUT_DIR = ML_OUTPUT_DIR

# ---------------------------------------------------------------------------
# Modelo de embeddings (Sentence-BERT multilingüe español/inglés)
# ---------------------------------------------------------------------------
MODEL_NAME = "paraphrase-multilingual-mpnet-base-v2"
DEVICE = "cuda"  # "cuda" | "cpu". Si no hay GPU, cae automáticamente a CPU.
BATCH_SIZE = 32
NORMALIZE_EMBEDDINGS = True
MAX_CHUNK_TOKENS = 128  # Troceo para textos largos (perfiles, ofertas, KAs)

# ---------------------------------------------------------------------------
# Clustering tripartito
# ---------------------------------------------------------------------------
KMEANS_K_RANGE = range(5, 31)
KMEANS_N_INIT = 20
KMEANS_RANDOM_STATE = 42

HIER_LINKAGE = "ward"
HIER_AFFINITY = "euclidean"  # Sobre vectores L2-normalizados equivale a coseno

HDBSCAN_MIN_CLUSTER_SIZE = 5
HDBSCAN_MIN_SAMPLES = 1
HDBSCAN_METRIC = "euclidean"

# ---------------------------------------------------------------------------
# Reducción de dimensionalidad (UMAP)
# ---------------------------------------------------------------------------
UMAP_N_COMPONENTS = 2
UMAP_N_NEIGHBORS = 15
UMAP_MIN_DIST = 0.1
UMAP_RANDOM_STATE = 42

# ---------------------------------------------------------------------------
# Alineación semántica (similitud / cobertura / brecha)
# ---------------------------------------------------------------------------
COSINE_THRESHOLD = 0.60  # legado: umbral fijo de referencia, no usado en CHG-01

# ---------------------------------------------------------------------------
# Asignación por asignatura y cobertura (CHG-01)
# ---------------------------------------------------------------------------
# Mínimo de asignaturas por área para considerar que un programa cubre el área.
# Se usa 2 (una sola asignatura aislada no se interpreta como "cobertura").
AREA_MIN_ASIG = 2
# Sensibilidad: mínimos evaluados para reportar robustez de la cobertura.
AREA_MIN_ASIG_GRID = (1, 2, 3)
# Mínimo de asignaturas para considerar cubierto un aviso laboral.
OFFER_MIN_ASIG = 1
# Malla de umbrales para calibrar la asignación múltiple sobre la etiqueta.
THRESHOLD_MIN = 0.30
THRESHOLD_MAX = 0.95
THRESHOLD_STEP = 0.01
# Métrica objetivo para elegir el umbral ("macro_f1" o "micro_f1").
COVERAGE_METRIC = "macro_f1"

# ---------------------------------------------------------------------------
# Análisis de estabilidad por bootstrap
# ---------------------------------------------------------------------------
BOOTSTRAP_ITERS = 100
BOOTSTRAP_SAMPLE_FRAC = 0.85

# Categorías auxiliares propias que no pertenecen a las 17 áreas oficiales ACM CS2023
# y deben excluirse del denominador de cobertura ACM (Obs. 4b).
AUXILIARY_TAXONOMY_CODES = frozenset({"BS", "CE", "CP", "CS", "EL", "FL"})
