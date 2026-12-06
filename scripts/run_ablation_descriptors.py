"""Carga descriptores desde Tesis/descriptores_universidades.json y ejecuta ablación título vs. título+descriptor (Obs. 2)."""

import json
import sqlite3
from pathlib import Path

import numpy as np

from config.settings import DB_PATH, ML_OUTPUT_DIR
from src.ml_pipeline import coverage_metrics, embeddings, similarity

DESCRIPTORES_JSON = Path("/home/poliguard/Escritorio/Fabi/Tesis/descriptores_universidades.json")


def load_descriptors_to_db(db_path: Path) -> int:
    data = json.loads(DESCRIPTORES_JSON.read_text(encoding="utf-8"))
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()

    cols = [r[1] for r in cur.execute("PRAGMA table_info(asignaturas)").fetchall()]
    if "descripcion" not in cols:
        cur.execute("ALTER TABLE asignaturas ADD COLUMN descripcion TEXT")

    updated = 0
    for uni in data:
        for m in uni.get("muestras", []):
            asig_id = m.get("asignatura_id")
            desc = (m.get("descripcion") or "").strip()
            if asig_id is not None and desc:
                cur.execute(
                    "UPDATE asignaturas SET descripcion = ? WHERE id = ?",
                    (desc, asig_id),
                )
                updated += cur.rowcount

    conn.commit()
    conn.close()
    return updated


def main():
    n_updated = load_descriptors_to_db(DB_PATH)
    print(f"[1/3] Descriptores cargados en SQLite: {n_updated} asignaturas.")

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    rows = cur.execute(
        """
        SELECT a.id, a.programa_id, a.nombre, a.descripcion, a.codigo_acm
        FROM asignaturas a
        WHERE a.descripcion IS NOT NULL AND TRIM(a.descripcion) != ''
        ORDER BY a.id
        """
    ).fetchall()
    taxo_rows = cur.execute(
        "SELECT codigo, nombre_es || '. ' || alcance_tematico FROM taxonomia_acm ORDER BY codigo"
    ).fetchall()
    conn.close()

    if not rows:
        print("[AVISO] No hay asignaturas con descripción en SQLite.")
        return

    ids, progs, nombres, descs, y_true = zip(*rows)
    area_codes = [r[0] for r in taxo_rows]
    ka_texts = [r[1] for r in taxo_rows]

    print(f"[2/3] Evaluando ablación en subconjunto con descriptores (n={len(rows)})...")
    model = embeddings.build_model()
    emb_ka = embeddings.encode_long_texts(model, ka_texts)

    # Línea base: solo título
    emb_title = embeddings.encode_texts(model, list(nombres), show_progress_bar=False)
    sim_title = similarity.cosine_matrix(emb_title, emb_ka)
    pred_title = np.asarray(area_codes)[coverage_metrics.assign_top1(sim_title)]
    res_title = coverage_metrics.evaluate_assignment(y_true, pred_title)

    # Enriquecido: título + descriptor
    rich_texts = [f"{n}. {d}" for n, d in zip(nombres, descs)]
    emb_rich = embeddings.encode_long_texts(model, rich_texts)
    sim_rich = similarity.cosine_matrix(emb_rich, emb_ka)
    pred_rich = np.asarray(area_codes)[coverage_metrics.assign_top1(sim_rich)]
    res_rich = coverage_metrics.evaluate_assignment(y_true, pred_rich)

    ablation = {
        "n_asignaturas": len(rows),
        "programas": sorted(set(progs)),
        "solo_titulo": res_title,
        "titulo_mas_descriptor": res_rich,
        "delta_accuracy": res_rich["accuracy"] - res_title["accuracy"],
        "delta_macro_f1": res_rich["macro_f1"] - res_title["macro_f1"],
    }

    out_path = Path(ML_OUTPUT_DIR) / "ablation_descriptores.json"
    out_path.write_text(json.dumps(ablation, ensure_ascii=False, indent=2), encoding="utf-8")

    print("[3/3] Resultados ablación:")
    print(f"   Solo título:         accuracy={res_title['accuracy']:.4f} | macro-F1={res_title['macro_f1']:.4f}")
    print(f"   Título + descriptor: accuracy={res_rich['accuracy']:.4f} | macro-F1={res_rich['macro_f1']:.4f}")
    print(f"   Delta:               accuracy={ablation['delta_accuracy']:+.4f} | macro-F1={ablation['delta_macro_f1']:+.4f}")
    print(f"   [OK] Guardado en {out_path}")


if __name__ == "__main__":
    main()
