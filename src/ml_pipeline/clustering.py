"""Estrategia tripartita de agrupamiento no supervisado y marco de evaluación.

Implementa K-Means, Agrupamiento Jerárquico (Ward) y HDBSCAN sobre los
embeddings normalizados, junto con las métricas intrínsecas (Silhouette,
Davies-Bouldin), externas (ARI, NMI, Pureza), el análisis de estabilidad por
bootstrap y la proyección UMAP.
"""

import numpy as np
from sklearn.cluster import KMeans, AgglomerativeClustering
from sklearn.metrics import (
    adjusted_rand_score,
    normalized_mutual_info_score,
    silhouette_score,
    davies_bouldin_score,
)
from sklearn.metrics.cluster import contingency_matrix
from sklearn.preprocessing import normalize as sk_normalize

from . import config

try:
    import hdbscan
    _HAS_HDBSCAN = True
except ImportError:  # pragma: no cover
    _HAS_HDBSCAN = False

try:
    import umap
    _HAS_UMAP = True
except ImportError:  # pragma: no cover
    _HAS_UMAP = False


def _as_l2(X):
    """Asegura que los vectores estén normalizados a norma L2 unitaria."""
    return sk_normalize(np.asarray(X, dtype=np.float64), norm="l2")


def _n_clusters(labels):
    """Número de clústeres, ignorando la etiqueta de ruido (-1)."""
    labels = np.asarray(labels)
    return len(set(labels) - {-1})


# ---------------------------------------------------------------------------
# Algoritmos
# ---------------------------------------------------------------------------
def run_kmeans(X, k, random_state=None, n_init=None):
    """K-Means con ``k`` clústeres sobre vectores L2-normalizados."""
    random_state = config.KMEANS_RANDOM_STATE if random_state is None else random_state
    n_init = config.KMEANS_N_INIT if n_init is None else n_init
    X = _as_l2(X)
    model = KMeans(n_clusters=k, n_init=n_init, random_state=random_state)
    labels = model.fit_predict(X)
    return labels, model


def search_kmeans_k(X, k_range=None, random_state=None):
    """Barre ``k`` y devuelve Silhouette/Davies-Bouldin por valor de ``k``."""
    k_range = config.KMEANS_K_RANGE if k_range is None else list(k_range)
    random_state = config.KMEANS_RANDOM_STATE if random_state is None else random_state
    X = _as_l2(X)
    results = []
    for k in k_range:
        labels, _ = run_kmeans(X, k, random_state=random_state)
        sil = silhouette_score(X, labels, metric="cosine")
        db = davies_bouldin_score(X, labels)
        results.append({"k": k, "silhouette": sil, "davies_bouldin": db})
    best = max(results, key=lambda r: r["silhouette"])
    return results, best


def run_hierarchical(X, n_clusters, linkage=None, affinity=None):
    """Agrupamiento jerárquico aglomerativo (Ward) con ``n_clusters`` grupos."""
    linkage = config.HIER_LINKAGE if linkage is None else linkage
    affinity = config.HIER_AFFINITY if affinity is None else affinity
    X = _as_l2(X)
    model = AgglomerativeClustering(
        n_clusters=n_clusters, linkage=linkage, metric=affinity
    )
    labels = model.fit_predict(X)
    return labels, model


def run_hdbscan(X, min_cluster_size=None, min_samples=None, metric=None):
    """HDBSCAN para detección de ruido/outliers. Exige ``hdbscan`` instalado."""
    if not _HAS_HDBSCAN:
        raise ImportError("hdbscan no está instalado: pip install hdbscan")
    min_cluster_size = (
        config.HDBSCAN_MIN_CLUSTER_SIZE
        if min_cluster_size is None
        else min_cluster_size
    )
    min_samples = config.HDBSCAN_MIN_SAMPLES if min_samples is None else min_samples
    metric = config.HDBSCAN_METRIC if metric is None else metric
    X = _as_l2(X)
    model = hdbscan.HDBSCAN(
        min_cluster_size=min_cluster_size,
        min_samples=min_samples,
        metric=metric,
    )
    labels = model.fit_predict(X)
    return labels, model


# ---------------------------------------------------------------------------
# Evaluación
# ---------------------------------------------------------------------------
def purity_score(y_true, y_pred):
    """Proporción de puntos cuyo clúster está dominado por una única clase."""
    y_true = np.asarray(y_true)
    y_pred = np.asarray(y_pred)
    contingency = contingency_matrix(y_true, y_pred)
    return float(contingency.max(axis=0).sum() / contingency.sum())


def evaluate_external(y_true, y_pred):
    """Métricas externas contra el *ground truth* ACM: ARI, NMI y Pureza."""
    y_true = np.asarray(y_true)
    y_pred = np.asarray(y_pred)
    return {
        "ARI": adjusted_rand_score(y_true, y_pred),
        "NMI": normalized_mutual_info_score(y_true, y_pred),
        "Purity": purity_score(y_true, y_pred),
    }


def evaluate_intrinsic(X, y_pred):
    """Métricas intrínsecas (geométricas): Silhouette y Davies-Bouldin."""
    X = _as_l2(X)
    y_pred = np.asarray(y_pred)
    n = _n_clusters(y_pred)
    if n < 2:
        return {"Silhouette": float("nan"), "Davies-Bouldin": float("nan")}
    return {
        "Silhouette": silhouette_score(X, y_pred, metric="cosine"),
        "Davies-Bouldin": davies_bouldin_score(X, y_pred),
    }


def bootstrap_stability(
    X, cluster_fn, iters=None, frac=None, random_state=None
):
    """Estabilidad del agrupamiento comparando pares de submuestras (ARI).

    En cada iteración se extraen dos submuestras sin reemplazo, se agrupa cada
    una y se calcula el ARI sobre los puntos comunes. Devuelve la media y la
    desviación estándar.
    """
    iters = config.BOOTSTRAP_ITERS if iters is None else iters
    frac = config.BOOTSTRAP_SAMPLE_FRAC if frac is None else frac
    random_state = config.KMEANS_RANDOM_STATE if random_state is None else random_state
    rng = np.random.default_rng(random_state)
    X = _as_l2(X)
    n = len(X)
    size = int(n * frac)
    ari_vals = []
    for _ in range(iters):
        idx_a = rng.choice(n, size=size, replace=False)
        idx_b = rng.choice(n, size=size, replace=False)
        common = np.intersect1d(idx_a, idx_b)
        if len(common) < 10:
            continue
        la = np.asarray(cluster_fn(X[idx_a]))
        lb = np.asarray(cluster_fn(X[idx_b]))
        pos_a = {int(v): i for i, v in enumerate(idx_a)}
        pos_b = {int(v): i for i, v in enumerate(idx_b)}
        y_a = la[[pos_a[int(c)] for c in common]]
        y_b = lb[[pos_b[int(c)] for c in common]]
        ari_vals.append(adjusted_rand_score(y_a, y_b))
    if not ari_vals:
        return {"mean": float("nan"), "std": float("nan"), "n": 0}
    return {
        "mean": float(np.mean(ari_vals)),
        "std": float(np.std(ari_vals)),
        "n": len(ari_vals),
    }


# ---------------------------------------------------------------------------
# Reducción de dimensionalidad
# ---------------------------------------------------------------------------
def reduce_umap(X, n_neighbors=None, min_dist=None, random_state=None):
    """Proyección UMAP a 2D para visualización en el dashboard."""
    if not _HAS_UMAP:
        raise ImportError("umap-learn no está instalado: pip install umap-learn")
    n_neighbors = config.UMAP_N_NEIGHBORS if n_neighbors is None else n_neighbors
    min_dist = config.UMAP_MIN_DIST if min_dist is None else min_dist
    random_state = config.UMAP_RANDOM_STATE if random_state is None else random_state
    X = _as_l2(X)
    reducer = umap.UMAP(
        n_components=config.UMAP_N_COMPONENTS,
        n_neighbors=n_neighbors,
        min_dist=min_dist,
        metric="cosine",
        random_state=random_state,
    )
    return reducer.fit_transform(X)
