"""Orquestación completa del pipeline de análisis curricular.

Ejecuta: (1) carga del corpus, (2) embeddings SBERT en GPU, (3) agrupamiento
tripartito (K-Means, Jerárquico, HDBSCAN) con evaluación híbrida, (4) reducción
UMAP y (5) cálculo de alineación semántica (coseno, cobertura, brecha).

Uso:
    python3 scripts/run_ml_pipeline.py
    # o bien, desde la raíz del repositorio:
    python3 -m src.ml_pipeline.main
"""

import json
from pathlib import Path

import numpy as np
import pandas as pd

from . import config, data_loader, embeddings, clustering, similarity


def _to_py(obj):
    """Convierte tipos numpy a tipos nativos de Python para serializar JSON."""
    if isinstance(obj, dict):
        return {k: _to_py(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_to_py(v) for v in obj]
    if isinstance(obj, np.floating):
        return float(obj)
    if isinstance(obj, np.integer):
        return int(obj)
    return obj


def _save_embeddings(output_dir, name, arr):
    path = output_dir / f"embeddings_{name}.npy"
    np.save(path, arr)
    print(f"   [OK] {path} -> {arr.shape}")


def main():
    print("=" * 70)
    print("PIPELINE DE ANÁLISIS CURRICULAR (SBERT + CLUSTERING)")
    print("=" * 70)

    output_dir = Path(config.OUTPUT_DIR)
    output_dir.mkdir(parents=True, exist_ok=True)

    # 1. Carga de datos ----------------------------------------------------
    print("\n[1/5] Carga del corpus desde SQLite...")
    df_asig = data_loader.load_asignaturas(config.DB_PATH)
    df_perf = data_loader.load_perfiles(config.DB_PATH)
    df_taxo = data_loader.load_taxonomia(config.DB_PATH)
    df_ofer = data_loader.load_ofertas(config.DB_PATH)
    print(
        f"   Asignaturas: {len(df_asig)} | Perfiles: {len(df_perf)} | "
        f"KAs ACM: {len(df_taxo)} | Ofertas: {len(df_ofer)}"
    )

    # 2. Embeddings --------------------------------------------------------
    print("\n[2/5] Generación de embeddings SBERT (GPU)...")
    model = embeddings.build_model()
    emb_asig = embeddings.encode_texts(model, df_asig["nombre"].tolist())
    emb_perf = embeddings.encode_long_texts(
        model, df_perf["perfil_egreso_oficial"].tolist()
    )
    ka_texts = (df_taxo["nombre_es"] + ". " + df_taxo["alcance_tematico"]).tolist()
    emb_ka = embeddings.encode_long_texts(model, ka_texts)
    emb_ofer = embeddings.encode_long_texts(
        model, df_ofer["descripcion_completa"].tolist()
    )

    _save_embeddings(output_dir, "asignaturas", emb_asig)
    _save_embeddings(output_dir, "perfiles", emb_perf)
    _save_embeddings(output_dir, "taxonomia_acm", emb_ka)
    _save_embeddings(output_dir, "ofertas", emb_ofer)

    # 3. Clustering tripartito --------------------------------------------
    print("\n[3/5] Agrupamiento tripartito sobre asignaturas...")
    gt = df_asig["codigo_acm"].to_numpy()
    n_gt = len(set(gt))

    k_search, k_best = clustering.search_kmeans_k(emb_asig)
    best_k = k_best["k"]
    print(f"   K-Means: mejor k={best_k} (Silhouette={k_best['silhouette']:.4f})")
    kmeans_labels, _ = clustering.run_kmeans(emb_asig, best_k)

    hier_labels, _ = clustering.run_hierarchical(emb_asig, n_clusters=n_gt)

    hdbscan_labels = None
    try:
        hdbscan_labels, hdb_model = clustering.run_hdbscan(emb_asig)
        noise = int((hdbscan_labels == -1).sum())
        print(
            f"   HDBSCAN: {clustering._n_clusters(hdbscan_labels)} clústeres, "
            f"{noise} outliers"
        )
    except ImportError as exc:
        print(f"   [AVISO] {exc}")

    # 4. Evaluación híbrida ------------------------------------------------
    print("\n[4/5] Evaluación intrínseca y externa...")
    results = {"kmeans_best_k": best_k, "ground_truth_clases": n_gt}

    def _evaluate(name, labels):
        if labels is None:
            return
        row = {"intrinseca": clustering.evaluate_intrinsic(emb_asig, labels)}
        row["externa"] = clustering.evaluate_external(gt, labels)
        row["n_clusters"] = clustering._n_clusters(labels)
        results[name] = row
        print(f"   {name}: {_to_py(row)}")

    _evaluate("kmeans", kmeans_labels)
    _evaluate("jerarquico", hier_labels)
    _evaluate("hdbscan", hdbscan_labels)

    kmeans_fn = lambda X: clustering.run_kmeans(X, best_k)[0]
    stab = clustering.bootstrap_stability(emb_asig, kmeans_fn)
    results["bootstrap_estabilidad_kmeans"] = stab
    print(f"   Estabilidad K-Means (ARI bootstrap): {stab}")

    # UMAP
    try:
        umap_coords = clustering.reduce_umap(emb_asig)
        print(f"   UMAP: {umap_coords.shape}")
    except ImportError as exc:
        print(f"   [AVISO] {exc}")
        umap_coords = None

    # 5. Alineación semántica ----------------------------------------------
    print("\n[5/5] Alineación semántica (coseno / cobertura / brecha)...")
    sim_asig_ka = similarity.cosine_matrix(emb_asig, emb_ka)
    sim_asig_ofer = similarity.cosine_matrix(emb_asig, emb_ofer)

    cov_ka = similarity.malla_coverage_report(
        df_asig, emb_asig, emb_ka, df_taxo["codigo"].tolist()
    )
    cov_ofer = similarity.malla_coverage_report(
        df_asig, emb_asig, emb_ofer, df_ofer["id"].tolist()
    )

    perfil_align = []
    for i, row in df_perf.iterrows():
        idx = df_asig.index[df_asig["programa_id"] == row["programa_id"]].to_numpy()
        if len(idx) == 0:
            continue
        malla_vec = emb_asig[idx].mean(axis=0, keepdims=True)
        cos = similarity.cosine_matrix(malla_vec, emb_perf[i : i + 1])[0, 0]
        perfil_align.append(
            {"programa_id": row["programa_id"], "coseno_malla_perfil": float(cos)}
        )

    results["cobertura_acm_por_programa"] = cov_ka
    results["cobertura_linkedin_por_programa"] = cov_ofer
    results["alineacion_malla_perfil"] = perfil_align

    np.save(output_dir / "similitud_asignaturas_acm.npy", sim_asig_ka)
    np.save(output_dir / "similitud_asignaturas_linkedin.npy", sim_asig_ofer)

    # 6. Exportación --------------------------------------------------------
    print("\n[Exportación] Consolidando resultados...")
    df_out = df_asig[["id", "programa_id", "nombre", "codigo_acm", "area_acm"]].copy()
    df_out["kmeans"] = kmeans_labels
    df_out["jerarquico"] = hier_labels
    df_out["hdbscan"] = hdbscan_labels
    if umap_coords is not None:
        df_out["umap_x"] = umap_coords[:, 0]
        df_out["umap_y"] = umap_coords[:, 1]
    df_out.to_csv(output_dir / "clustering_resultados.csv", index=False)

    ksearch_df = pd.DataFrame(k_search)
    ksearch_df.to_csv(output_dir / "kmeans_busqueda_k.csv", index=False)

    with open(output_dir / "resumen_evaluacion.json", "w", encoding="utf-8") as f:
        json.dump(_to_py(results), f, ensure_ascii=False, indent=2)

    dashboard = {
        "asignaturas": _to_py(df_out.to_dict(orient="records")),
        "evaluacion": _to_py(results),
    }
    with open(output_dir / "dashboard_data.json", "w", encoding="utf-8") as f:
        json.dump(dashboard, f, ensure_ascii=False, indent=2)

    print("\n[ÉXITO] Pipeline completado. Resultados en:")
    for p in sorted(output_dir.iterdir()):
        print(f"   - {p.name}")


if __name__ == "__main__":
    main()
