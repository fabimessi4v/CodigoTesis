"""Extrae una muestra aleatoria estratificada de 150 asignaturas para doble etiquetado (Obs. 4a)."""

import sqlite3
from pathlib import Path
import pandas as pd

from config.settings import DB_PATH

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def main(n_sample: int = 150, seed: int = 42):
    conn = sqlite3.connect(DB_PATH)
    df = pd.read_sql_query(
        """
        SELECT a.id, a.programa_id, p.nombre_carrera, a.periodo, a.nombre, a.codigo_acm
        FROM asignaturas a
        JOIN programas p ON p.id = a.programa_id
        ORDER BY a.id
        """,
        conn,
    )
    conn.close()

    # Muestreo estratificado proporcional por programa
    frac = min(1.0, n_sample / len(df))
    parts = [
        g.sample(max(1, round(len(g) * frac)), random_state=seed)
        for _, g in df.groupby("programa_id")
    ]
    sample = pd.concat(parts, ignore_index=True)
    if len(sample) > n_sample:
        sample = sample.sample(n=n_sample, random_state=seed).sort_values("id")

    out_dir = Path(PROJECT_ROOT) / "output" / "kappa"
    out_dir.mkdir(parents=True, exist_ok=True)

    # Archivo ciego para el segundo etiquetador (sin codigo_acm)
    blind_path = out_dir / "muestra_150_ciega.csv"
    blind = sample[["id", "programa_id", "nombre_carrera", "periodo", "nombre"]].copy()
    blind["codigo_acm_etiquetador_2"] = ""
    blind.to_csv(blind_path, index=False, encoding="utf-8")

    # Archivo de referencia con la etiqueta original para cruzar después
    ref_path = out_dir / "muestra_150_referencia.csv"
    sample.to_csv(ref_path, index=False, encoding="utf-8")

    print(f"[OK] Muestra de {len(sample)} asignaturas exportada a:")
    print(f"     - Ciega (para 2do etiquetador): {blind_path}")
    print(f"     - Referencia (ground truth):    {ref_path}")


if __name__ == "__main__":
    main()
