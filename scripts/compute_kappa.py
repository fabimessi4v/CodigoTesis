"""Calcula el coeficiente kappa de Cohen entre el etiquetado original y el segundo etiquetador (Obs. 4a)."""

from pathlib import Path
import pandas as pd
from sklearn.metrics import cohen_kappa_score, accuracy_score

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def main():
    kappa_dir = Path(PROJECT_ROOT) / "output" / "kappa"
    ref = pd.read_csv(kappa_dir / "muestra_150_referencia.csv")
    blind = pd.read_csv(kappa_dir / "muestra_150_ciega.csv")

    merged = ref.merge(blind[["id", "codigo_acm_etiquetador_2"]], on="id", how="inner")
    merged = merged.dropna(subset=["codigo_acm", "codigo_acm_etiquetador_2"])
    merged["codigo_acm_etiquetador_2"] = (
        merged["codigo_acm_etiquetador_2"].astype(str).str.strip().str.upper()
    )
    merged = merged[merged["codigo_acm_etiquetador_2"] != ""]

    if merged.empty:
        print("[AVISO] Aún no hay etiquetas en 'codigo_acm_etiquetador_2' dentro de muestra_150_ciega.csv.")
        return

    y1 = merged["codigo_acm"].astype(str).str.strip().str.upper()
    y2 = merged["codigo_acm_etiquetador_2"]
    kappa = cohen_kappa_score(y1, y2)
    acc = accuracy_score(y1, y2)
    print(f"Evaluadas: {len(merged)} asignaturas")
    print(f"Acuerdo bruto: {acc:.4f}")
    print(f"Kappa de Cohen: {kappa:.4f}")


if __name__ == "__main__":
    main()
