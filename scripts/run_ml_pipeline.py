#!/usr/bin/env python3
"""
Punto de Entrada CLI: Pipeline de Modelado y Análisis Semántico.

Uso:
    python3 scripts/run_ml_pipeline.py                # embeddings + clustering + métricas
    python3 scripts/run_ml_pipeline.py --visualize    # además genera las figuras PNG

Requiere la base de datos `data/processed/tesis_curricular.db` (que genera
`scripts/run_etl.py`) y las dependencias de modelado declaradas en
`requirements.txt` (sentence-transformers, scikit-learn, umap-learn, etc.).

Los artefactos se escriben en `output/ml_pipeline/`.
"""

import argparse
import sys
from pathlib import Path

# Añadir la raíz del repositorio al PYTHONPATH para importaciones absolutas
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def main():
    """Ejecuta el pipeline de modelado y, opcionalmente, la visualización."""
    parser = argparse.ArgumentParser(
        description="Pipeline de modelado curricular (SBERT + clustering)."
    )
    parser.add_argument(
        "--visualize",
        action="store_true",
        help="Genera además las figuras PNG a partir de los artefactos exportados.",
    )
    args = parser.parse_args()

    from src.ml_pipeline.main import main as run_pipeline

    run_pipeline()

    if args.visualize:
        from src.ml_pipeline.visualization import main as run_visualization

        run_visualization()


if __name__ == "__main__":
    main()
