"""Asignación por asignatura y cobertura curricular (CHG-01).

La cobertura deja de calcularse con el vector promedio de la malla y se
resuelve a nivel de asignatura:

1. Cada asignatura se asigna al área ACM más similar (top-1) o a todas las
   áreas que superen un umbral calibrado sobre la etiqueta manual.
2. La asignación se evalúa contra el *ground truth* con exactitud y F1 macro.
3. El umbral se calibra sobre los mismos datos etiquetados (no se fija en 0,60).
4. Un programa cubre un área si tiene al menos ``min_courses`` asignaturas en
   ella; la cobertura automática se compara con la derivada de las etiquetas.
5. Las ofertas laborales se comparan asignatura por asignatura (no contra el
   promedio de la malla).
"""

from __future__ import annotations

from typing import Iterable, List, Sequence

import numpy as np
from sklearn.metrics import accuracy_score, f1_score


def _as_index(y_true: Iterable, classes: Sequence) -> np.ndarray:
    """Convierte etiquetas (códigos o índices) a índices de ``classes``."""
    classes = list(classes)
    where = {c: i for i, c in enumerate(classes)}
    out: List[int] = []
    for y in y_true:
        if isinstance(y, (int, np.integer)):
            out.append(int(y))
        else:
            out.append(where[y])
    return np.asarray(out, dtype=int)


# ---------------------------------------------------------------------------
# Asignación
# ---------------------------------------------------------------------------
def assign_top1(cos_sim: np.ndarray) -> np.ndarray:
    """Asigna cada fila (asignatura) a la columna (área) más similar."""
    return np.asarray(cos_sim).argmax(axis=1)


def assign_by_threshold(cos_sim: np.ndarray, threshold: float) -> np.ndarray:
    """Máscara booleana de asignaciones con similitud ``>= threshold``."""
    return np.asarray(cos_sim) >= float(threshold)


# ---------------------------------------------------------------------------
# Evaluación de la asignación contra la etiqueta manual
# ---------------------------------------------------------------------------
def evaluate_assignment(y_true: Iterable, y_pred: Iterable) -> dict:
    """Exactitud y F1 macro/weighted de la asignación top-1 vs. etiqueta."""
    y_true = np.asarray(y_true)
    y_pred = np.asarray(y_pred)
    return {
        "n": int(len(y_true)),
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "macro_f1": float(f1_score(y_true, y_pred, average="macro", zero_division=0)),
        "weighted_f1": float(
            f1_score(y_true, y_pred, average="weighted", zero_division=0)
        ),
    }


def calibrate_threshold(
    cos_sim: np.ndarray,
    y_true: Iterable,
    classes: Sequence,
    thresholds: Iterable[float] | None = None,
    metric: str = "macro_f1",
) -> dict:
    """Calibra el umbral de asignación múltiple maximizando F1 (macro o micro).

    ``y_true`` puede contener códigos o índices de ``classes``. El umbral se
    calibra sobre los mismos datos etiquetados, tal como solicita la revisión.
    Devuelve el umbral óptimo, sus métricas y la curva evaluada.
    """
    cos_sim = np.asarray(cos_sim, dtype=float)
    classes = list(classes)
    y_idx = _as_index(y_true, classes)
    n, k = cos_sim.shape
    one_hot = np.zeros((n, k), dtype=int)
    one_hot[np.arange(n), y_idx] = 1

    if thresholds is None:
        thresholds = np.round(np.arange(0.30, 0.951, 0.01), 2)

    curve = []
    best = None
    for t in thresholds:
        pred = (cos_sim >= float(t)).astype(int)
        macro = f1_score(one_hot, pred, average="macro", zero_division=0)
        micro = f1_score(one_hot, pred, average="micro", zero_division=0)
        row = {
            "threshold": float(t),
            "macro_f1": float(macro),
            "micro_f1": float(micro),
        }
        curve.append(row)
        score = row[metric]
        if best is None or score > best["score"]:
            best = {"score": float(score), "row": row}

    return {
        "metric": metric,
        "threshold": best["row"]["threshold"],
        "macro_f1": best["row"]["macro_f1"],
        "micro_f1": best["row"]["micro_f1"],
        "curve": curve,
    }


# ---------------------------------------------------------------------------
# Cobertura por programa a nivel de asignatura
# ---------------------------------------------------------------------------
def _counts_by_area(codes: np.ndarray, area_codes: Sequence) -> dict:
    return {a: int((codes == a).sum()) for a in area_codes}


def _coverage_from_counts(
    n_courses: int, counts: dict, area_codes: Sequence, min_courses: int
) -> dict:
    covered = [a for a in area_codes if counts[a] >= min_courses]
    n_areas = len(area_codes)
    in_covered = sum(counts[a] for a in covered)
    return {
        "areas_cubiertas": len(covered),
        "areas_cubiertas_lista": covered,
        "area_coverage_rate": (len(covered) / n_areas) if n_areas else 0.0,
        "course_coverage_rate": (in_covered / n_courses) if n_courses else 0.0,
    }


def program_coverage(
    program_ids: Iterable,
    label_codes: Iterable,
    predicted_codes: Iterable,
    area_codes: Sequence,
    min_courses: int = 1,
) -> List[dict]:
    """Cobertura por programa (automática y de referencia) a nivel de asignatura.

    - ``label_codes``: código ACM *ground truth* de cada asignatura.
    - ``predicted_codes``: código ACM asignado automáticamente a cada asignatura.
    - ``min_courses``: mínimo de asignaturas para considerar cubierta un área.

    Devuelve una fila por programa con conteos por área, tasas de cobertura
    automática y de etiqueta, y métricas de concordancia entre ambas.
    """
    program_ids = np.asarray(program_ids)
    label_codes = np.asarray(label_codes)
    predicted_codes = np.asarray(predicted_codes)
    area_codes = list(area_codes)

    rows = []
    for pid in sorted(set(program_ids.tolist())):
        mask = program_ids == pid
        n_courses = int(mask.sum())
        auto_counts = _counts_by_area(predicted_codes[mask], area_codes)
        label_counts = _counts_by_area(label_codes[mask], area_codes)

        auto = _coverage_from_counts(n_courses, auto_counts, area_codes, min_courses)
        ref = _coverage_from_counts(n_courses, label_counts, area_codes, min_courses)

        set_auto = set(auto["areas_cubiertas_lista"])
        set_ref = set(ref["areas_cubiertas_lista"])
        inter = len(set_auto & set_ref)
        union = len(set_auto | set_ref)
        precision = inter / len(set_auto) if set_auto else 0.0
        recall = inter / len(set_ref) if set_ref else 0.0
        f1 = (
            2 * precision * recall / (precision + recall)
            if (precision + recall)
            else 0.0
        )

        rows.append(
            {
                "programa_id": pid,
                "n_asignaturas": n_courses,
                "min_asignaturas_por_area": int(min_courses),
                "asignaturas_por_area_auto": auto_counts,
                "asignaturas_por_area_label": label_counts,
                "areas_cubiertas_auto": auto["areas_cubiertas"],
                "areas_cubiertas_label": ref["areas_cubiertas"],
                "area_coverage_rate_auto": auto["area_coverage_rate"],
                "area_coverage_rate_label": ref["area_coverage_rate"],
                "course_coverage_rate_auto": auto["course_coverage_rate"],
                "course_coverage_rate_label": ref["course_coverage_rate"],
                "abs_error_area_coverage": abs(
                    auto["area_coverage_rate"] - ref["area_coverage_rate"]
                ),
                "jaccard_areas": (inter / union) if union else 1.0,
                "coverage_f1_areas": float(f1),
            }
        )
    return rows


def summarize_program_coverage(rows: List[dict]) -> dict:
    """Promedio de las métricas de cobertura sobre todos los programas."""
    keys = [
        "area_coverage_rate_auto",
        "area_coverage_rate_label",
        "course_coverage_rate_auto",
        "course_coverage_rate_label",
        "abs_error_area_coverage",
        "jaccard_areas",
        "coverage_f1_areas",
    ]
    if not rows:
        return {k: float("nan") for k in keys} | {"n_programas": 0}
    summary = {k: float(np.mean([r[k] for r in rows])) for k in keys}
    summary["n_programas"] = len(rows)
    return summary


# ---------------------------------------------------------------------------
# Cobertura de ofertas laborales (asignatura vs. cada aviso)
# ---------------------------------------------------------------------------
def offer_coverage(
    program_ids: Iterable,
    cos_sim: np.ndarray,
    reference_ids: Sequence,
    threshold: float,
    min_courses: int = 1,
) -> List[dict]:
    """Cobertura de ofertas por programa comparando cada asignatura vs. cada aviso.

    Un aviso se considera cubierto si al menos ``min_courses`` asignaturas del
    programa alcanzan ``cos >= threshold``. Además se reporta la tasa de
    asignaturas que resultan *mejor match* de al menos un aviso (métrica a nivel
    de asignatura, no múltiplo del número de avisos).
    """
    program_ids = np.asarray(program_ids)
    cos_sim = np.asarray(cos_sim, dtype=float)
    reference_ids = list(reference_ids)
    n_ref = len(reference_ids)

    rows = []
    for pid in sorted(set(program_ids.tolist())):
        sub = cos_sim[program_ids == pid]  # (n_asig, n_ref)
        n_asig = sub.shape[0]
        covered = (sub >= float(threshold)).sum(axis=0) >= int(min_courses)
        best_idx = sub.argmax(axis=0) if n_asig else np.array([], dtype=int)
        matched_courses = len(set(best_idx[covered].tolist())) if covered.any() else 0

        rows.append(
            {
                "programa_id": pid,
                "n_asignaturas": int(n_asig),
                "n_avisos": int(n_ref),
                "avisos_cubiertos": int(covered.sum()),
                "offer_coverage_rate": (float(covered.sum() / n_ref) if n_ref else 0.0),
                "asignaturas_mejor_match": int(matched_courses),
                "course_match_rate": (matched_courses / n_asig) if n_asig else 0.0,
                "mejor_similitud_media": (
                    float(sub.max(axis=0).mean()) if n_asig else 0.0
                ),
            }
        )
    return rows
