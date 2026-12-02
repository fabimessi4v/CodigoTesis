"""Visualización de resultados del pipeline de análisis curricular.

Genera figuras (PNG) a partir de los artefactos exportados en ``output/``:
proyección UMAP, curva de selección de ``k``, dendrograma, diagrama de
silueta, mapas de calor de similitud y cobertura por programa.

Uso:
    python3 scripts/run_ml_pipeline.py --visualize
    # o bien, desde la raíz del repositorio:
    python3 -m src.ml_pipeline.visualization
"""

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from scipy.cluster.hierarchy import dendrogram, linkage

from . import config, data_loader

OUT = Path(config.OUTPUT_DIR)
FIG_DIR = OUT / "figures"

sns.set_theme(style="white", context="notebook")


def _n_colors(n):
    """Paleta cualitativa cíclica para ``n`` categorías."""
    base = plt.get_cmap("tab20").colors + plt.get_cmap("tab20b").colors
    return [base[i % len(base)] for i in range(n)]


def _scatter_colors(labels):
    labels = np.asarray(labels)
    uniq = sorted({x for x in labels if x != -1})
    palette = _n_colors(max(len(uniq), 1))
    mapping = {u: palette[i % len(palette)] for i, u in enumerate(uniq)}
    colors = ["#999999" if l == -1 else mapping.get(l, "#999999") for l in labels]
    return colors, uniq


# ---------------------------------------------------------------------------
# 1. Proyección UMAP
# ---------------------------------------------------------------------------
def plot_umap(df):
    fig, axes = plt.subplots(2, 2, figsize=(15, 13))
    specs = [
        ("codigo_acm", "Ground Truth ACM", axes[0, 0]),
        ("kmeans", "K-Means", axes[0, 1]),
        ("jerarquico", "Jerárquico (Ward)", axes[1, 0]),
        ("hdbscan", "HDBSCAN", axes[1, 1]),
    ]
    for col, title, ax in specs:
        if col not in df.columns:
            continue
        colors, uniq = _scatter_colors(df[col].to_numpy())
        ax.scatter(df["umap_x"], df["umap_y"], c=colors, s=14, alpha=0.85)
        ax.set_title(f"{title} ({len(uniq)} clústeres)")
        ax.set_xlabel("UMAP 1")
        ax.set_ylabel("UMAP 2")
    fig.suptitle("Proyección UMAP de las 746 asignaturas", fontsize=15)
    fig.tight_layout(rect=[0, 0, 1, 0.97])
    return fig


# ---------------------------------------------------------------------------
# 2. Curva de selección de k (K-Means)
# ---------------------------------------------------------------------------
def plot_kmeans_search(ksearch):
    ks = [r["k"] for r in ksearch]
    sil = [r["silhouette"] for r in ksearch]
    db = [r["davies_bouldin"] for r in ksearch]
    fig, ax1 = plt.subplots(figsize=(9, 5))
    ax1.plot(ks, sil, "o-", color="#1f77b4", label="Silhouette")
    ax1.set_xlabel("k")
    ax1.set_ylabel("Silhouette (coseno)", color="#1f77b4")
    ax1.tick_params(axis="y", labelcolor="#1f77b4")
    ax2 = ax1.twinx()
    ax2.plot(ks, db, "s--", color="#d62728", label="Davies-Bouldin")
    ax2.set_ylabel("Davies-Bouldin", color="#d62728")
    ax2.tick_params(axis="y", labelcolor="#d62728")
    best = max(ksearch, key=lambda r: r["silhouette"])
    ax1.axvline(best["k"], color="gray", ls=":", alpha=0.7)
    ax1.set_title(
        f"Selección de k — mejor k={best['k']} (Silhouette={best['silhouette']:.3f})"
    )
    ax1.grid(alpha=0.3)
    fig.tight_layout()
    return fig


# ---------------------------------------------------------------------------
# 3. Dendrograma jerárquico
# ---------------------------------------------------------------------------
def plot_dendrogram(emb):
    Z = linkage(emb, method="ward", metric="euclidean")
    fig, ax = plt.subplots(figsize=(16, 6))
    dendrogram(
        Z,
        ax=ax,
        truncate_mode="level",
        p=5,
        leaf_rotation=90,
        leaf_font_size=8,
        color_threshold=0.7 * Z[-1, 2],
    )
    ax.set_title("Dendrograma jerárquico (Ward) — asignaturas")
    ax.set_xlabel("Asignatura (índice)")
    ax.set_ylabel("Distancia")
    fig.tight_layout()
    return fig


# ---------------------------------------------------------------------------
# 4. Diagrama de silueta del K-Means óptimo
# ---------------------------------------------------------------------------
def plot_silhouette(emb, labels):
    from sklearn.metrics import silhouette_samples, silhouette_score

    labels = np.asarray(labels)
    n_clusters = len(set(labels))
    sil_vals = silhouette_samples(emb, labels, metric="cosine")
    avg = silhouette_score(emb, labels, metric="cosine")

    fig, ax = plt.subplots(figsize=(10, 8))
    y_lower = 10
    order = np.argsort(labels)
    for c in sorted(set(labels)):
        vals = sil_vals[order[np.where(labels[order] == c)[0]]]
        vals.sort()
        size = len(vals)
        y_upper = y_lower + size
        color = plt.cm.viridis(c / max(n_clusters - 1, 1))
        ax.fill_betweenx(
            np.arange(y_lower, y_upper),
            0,
            vals,
            facecolor=color,
            edgecolor=color,
            alpha=0.7,
        )
        ax.text(-0.05, y_lower + 0.5 * size, str(c))
        y_lower = y_upper + 10
    ax.axvline(x=avg, color="red", linestyle="--", label=f"Promedio = {avg:.3f}")
    ax.set_title(f"Diagrama de silueta K-Means (k={n_clusters})")
    ax.set_xlabel("Coeficiente de silueta (coseno)")
    ax.set_ylabel("Clúster")
    ax.legend()
    fig.tight_layout()
    return fig


# ---------------------------------------------------------------------------
# 5. Mapas de calor de similitud
# ---------------------------------------------------------------------------
def _cosine(A, B):
    A = A / (np.linalg.norm(A, axis=1, keepdims=True) + 1e-12)
    B = B / (np.linalg.norm(B, axis=1, keepdims=True) + 1e-12)
    return A @ B.T


def plot_heatmap(
    matrix,
    x_labels,
    y_labels,
    title,
    figsize,
    annot=True,
    vmin=0,
    vmax=1,
    fmt=".2f",
):
    df = pd.DataFrame(matrix, index=y_labels, columns=x_labels)
    fig, ax = plt.subplots(figsize=figsize)
    sns.heatmap(
        df,
        cmap="YlOrRd",
        vmin=vmin,
        vmax=vmax,
        annot=annot,
        fmt=fmt,
        linewidths=0.3,
        linecolor="white",
        ax=ax,
        annot_kws={"size": 7},
    )
    ax.set_title(title)
    ax.set_xlabel("")
    ax.set_ylabel("")
    plt.setp(ax.get_xticklabels(), rotation=45, ha="right", fontsize=8)
    plt.setp(ax.get_yticklabels(), rotation=0, fontsize=8)
    fig.tight_layout()
    return fig


# ---------------------------------------------------------------------------
# 6. Cobertura por programa
# ---------------------------------------------------------------------------
def plot_coverage(resumen):
    cov_acm = resumen["cobertura_acm_por_programa"]
    cov_lin = {r["programa_id"]: r for r in resumen["cobertura_linkedin_por_programa"]}
    progs = [r["programa_id"] for r in cov_acm]
    v_auto = [r["area_coverage_rate_auto"] for r in cov_acm]
    v_label = [r["area_coverage_rate_label"] for r in cov_acm]
    v_ofer = [cov_lin.get(p, {}).get("offer_coverage_rate", 0.0) for p in progs]
    umbral = resumen.get("umbral_cobertura")

    x = np.arange(len(progs))
    w = 0.27
    fig, ax = plt.subplots(figsize=(13, 5))
    ax.bar(x - w, v_auto, w, label="ACM (asignación automática)", color="#1f77b4")
    ax.bar(x, v_label, w, label="ACM (etiqueta manual)", color="#2ca02c")
    ax.bar(x + w, v_ofer, w, label="Ofertas LinkedIn", color="#ff7f0e")
    ax.set_xticks(x)
    ax.set_xticklabels(progs, rotation=45, ha="right", fontsize=9)
    ax.set_ylabel("Tasa de cobertura")
    subtitulo = f" (umbral calibrado = {umbral:.2f})" if umbral is not None else ""
    ax.set_title(f"Cobertura por programa a nivel de asignatura{subtitulo}")
    ax.legend()
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    return fig


def main():
    print("Generando visualizaciones...")
    FIG_DIR.mkdir(parents=True, exist_ok=True)

    df = pd.read_csv(OUT / "clustering_resultados.csv")
    emb_asig = np.load(OUT / "embeddings_asignaturas.npy")
    emb_ofer = np.load(OUT / "embeddings_ofertas.npy")

    ofer = data_loader.load_ofertas(config.DB_PATH)
    asig = data_loader.load_asignaturas(config.DB_PATH)

    with open(OUT / "resumen_evaluacion.json", encoding="utf-8") as f:
        resumen = json.load(f)
    with open(OUT / "kmeans_busqueda_k.csv", encoding="utf-8") as f:
        ksearch = pd.read_csv(f).to_dict(orient="records")

    def _save(fig, name):
        path = FIG_DIR / name
        fig.savefig(path, dpi=150, bbox_inches="tight")
        plt.close(fig)
        print(f"   [OK] {path}")

    # 1. UMAP
    _save(plot_umap(df), "umap_clusters.png")

    # 2. Selección de k
    _save(plot_kmeans_search(ksearch), "kmeans_seleccion_k.png")

    # 3. Dendrograma
    _save(plot_dendrogram(emb_asig), "dendrograma_jerarquico.png")

    # 4. Silueta
    _save(plot_silhouette(emb_asig, df["kmeans"].to_numpy()), "silueta_kmeans.png")

    # 5. Heatmap malla × ACM: conteo de asignaturas por área (CHG-01)
    progs = sorted(asig["programa_id"].unique())
    malla_emb = np.vstack(
        [emb_asig[asig["programa_id"] == p].mean(axis=0) for p in progs]
    )
    area_codes = resumen["taxonomia_codigos"]
    cov_acm = {r["programa_id"]: r for r in resumen["cobertura_acm_por_programa"]}
    counts = np.array(
        [
            [cov_acm[p]["asignaturas_por_area_auto"].get(a, 0) for a in area_codes]
            for p in progs
        ]
    )
    _save(
        plot_heatmap(
            counts,
            area_codes,
            progs,
            "Asignaturas por área ACM (asignación automática por asignatura)",
            figsize=(12, 8),
            vmin=0,
            vmax=max(int(counts.max()), 1),
            fmt="d",
        ),
        "heatmap_malla_acm.png",
    )

    # 6. Heatmap malla × sector (TI / No-TI)
    ofer["sector"] = ofer["sector"].fillna("Sin sector")
    sectores = sorted(ofer["sector"].unique())
    sector_emb = np.vstack(
        [emb_ofer[ofer["sector"] == s].mean(axis=0) for s in sectores]
    )
    sim_malla_sec = _cosine(malla_emb, sector_emb)
    _save(
        plot_heatmap(
            sim_malla_sec,
            sectores,
            progs,
            "Similitud coseno: malla curricular × sector laboral",
            figsize=(6, 8),
            annot=True,
        ),
        "heatmap_malla_sector.png",
    )

    # 7. Heatmap malla × rol_categoria
    ofer["rol_categoria"] = (
        ofer["rol_categoria"].fillna("").replace("", "Sin categoría")
    )
    roles = sorted(ofer["rol_categoria"].unique())
    rol_emb = np.vstack(
        [emb_ofer[ofer["rol_categoria"] == r].mean(axis=0) for r in roles]
    )
    sim_malla_rol = _cosine(malla_emb, rol_emb)
    _save(
        plot_heatmap(
            sim_malla_rol,
            roles,
            progs,
            "Similitud coseno: malla curricular × rol laboral",
            figsize=(8, 8),
        ),
        "heatmap_malla_rol.png",
    )

    # 8. Cobertura
    _save(plot_coverage(resumen), "cobertura_por_programa.png")

    print("\n[ÉXITO] Figuras generadas en:", FIG_DIR)


if __name__ == "__main__":
    main()
