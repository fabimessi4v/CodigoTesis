"""Métricas de alineación semántica entre mallas, estándares y mercado laboral.

Calcula similitud de coseno, tasa de cobertura y brecha semántica entre los
vectores de asignaturas y las fuentes de referencia (ACM/IEEE y LinkedIn).
"""

import numpy as np
from sklearn.metrics.pairwise import cosine_similarity

from . import config


def cosine_matrix(A, B):
    """Matriz de similitud de coseno entre los vectores de ``A`` y ``B``."""
    return cosine_similarity(np.asarray(A), np.asarray(B))


def coverage_rate(cos_sim, threshold=None):
    """Tasa de cobertura: fracción de referencias cubiertas por al menos un
    elemento con similitud de coseno >= umbral."""
    threshold = config.COSINE_THRESHOLD if threshold is None else threshold
    cos_sim = np.asarray(cos_sim)
    covered = (cos_sim.max(axis=0) >= threshold).sum()
    return float(covered / cos_sim.shape[1])


def semantic_gap(cos_sim):
    """Índice de brecha semántica = 1 - cos(theta)."""
    return 1.0 - np.asarray(cos_sim)


def malla_coverage_report(asignaturas_df, emb_asignaturas, emb_ref, ref_ids):
    """Cobertura por programa frente a una fuente de referencia.

    ``asignaturas_df`` debe contener la columna ``programa_id`` y ``emb_ref``
    los vectores de la referencia con sus ``ref_ids`` correspondientes.
    """
    rows = []
    for programa_id, grp in asignaturas_df.groupby("programa_id"):
        idx = grp.index.to_numpy()
        cos_sim = cosine_matrix(emb_asignaturas[idx], emb_ref)
        rows.append(
            {
                "programa_id": programa_id,
                "num_asignaturas": len(idx),
                "coverage": coverage_rate(cos_sim),
            }
        )
    return rows
