"""
Pruebas de CHG-01: asignación por asignatura y cobertura curricular.

Proyecto de Tesis USACH - Fabián Ibarra Norambuena.

Verifican que la cobertura:
  * se calcule por asignatura (no con el vector promedio de la malla),
  * se evalúe contra la etiqueta manual (exactitud y F1 macro),
  * calibre el umbral sobre los mismos datos etiquetados,
  * compare la cobertura automática con la derivada de las etiquetas,
  * trate los avisos asignatura por asignatura.

Las pruebas requieren numpy/scikit-learn (pipeline de modelado). Si no están
disponibles, se omiten automáticamente para no romper la suite base.
"""

import sys
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

try:
    import numpy as np

    from src.ml_pipeline import coverage_metrics as cm

    HAVE_CORE = True
    CORE_ERROR = None
except Exception as exc:  # pragma: no cover - depende del entorno
    HAVE_CORE = False
    CORE_ERROR = exc

try:
    import pandas as pd  # noqa: F401

    from config.settings import DB_PATH
    from src.ml_pipeline import data_loader

    HAVE_DATA = HAVE_CORE and DB_PATH.exists()
    DATA_ERROR = None
except Exception as exc:  # pragma: no cover - depende del entorno
    HAVE_DATA = False
    DATA_ERROR = exc


# ---------------------------------------------------------------------------
# Asignación y evaluación
# ---------------------------------------------------------------------------
@unittest.skipUnless(HAVE_CORE, f"requiere numpy/scikit-learn ({CORE_ERROR})")
class TestAssignment(unittest.TestCase):
    def test_assign_top1(self):
        sim = np.array([[0.1, 0.9, 0.2], [0.8, 0.1, 0.3]])
        np.testing.assert_array_equal(cm.assign_top1(sim), [1, 0])

    def test_assign_by_threshold(self):
        sim = np.array([[0.1, 0.9, 0.85], [0.8, 0.1, 0.3]])
        mask = cm.assign_by_threshold(sim, 0.85)
        np.testing.assert_array_equal(
            mask, [[False, True, True], [False, False, False]]
        )

    def test_evaluate_assignment_accuracy(self):
        result = cm.evaluate_assignment(["A", "B", "A", "B"], ["A", "B", "B", "B"])
        self.assertEqual(result["n"], 4)
        self.assertAlmostEqual(result["accuracy"], 0.75)
        self.assertGreater(result["macro_f1"], 0.0)

    def test_calibrate_threshold_separable(self):
        classes = ["A", "B", "C"]
        sim = np.array(
            [
                [0.90, 0.05, 0.05],
                [0.05, 0.90, 0.05],
                [0.05, 0.05, 0.90],
            ]
        )
        grid = np.arange(0.30, 0.96, 0.05)
        result = cm.calibrate_threshold(sim, ["A", "B", "C"], classes, thresholds=grid)
        # Con datos separables una sola área supera cualquier umbral razonable.
        self.assertGreaterEqual(result["macro_f1"], 0.99)
        self.assertGreaterEqual(result["threshold"], 0.30)
        self.assertLessEqual(result["threshold"], 0.95)
        self.assertEqual(len(result["curve"]), len(grid))

    def test_calibrate_threshold_curve_shape(self):
        classes = ["A", "B"]
        sim = np.array([[0.8, 0.2], [0.3, 0.7], [0.6, 0.4]])
        result = cm.calibrate_threshold(sim, ["A", "B", "A"], classes)
        self.assertEqual(result["metric"], "macro_f1")
        for row in result["curve"]:
            self.assertIn("threshold", row)
            self.assertIn("macro_f1", row)
            self.assertIn("micro_f1", row)


# ---------------------------------------------------------------------------
# Cobertura por programa
# ---------------------------------------------------------------------------
@unittest.skipUnless(HAVE_CORE, f"requiere numpy/scikit-learn ({CORE_ERROR})")
class TestProgramCoverage(unittest.TestCase):
    AREAS = ["A", "B", "C"]

    def test_counts_and_coverage_rates(self):
        progs = ["P"] * 5
        labels = ["A", "A", "A", "A", "B"]
        preds = ["A", "A", "A", "A", "B"]
        rows = cm.program_coverage(progs, labels, preds, self.AREAS, min_courses=1)
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row["n_asignaturas"], 5)
        self.assertEqual(row["asignaturas_por_area_auto"], {"A": 4, "B": 1, "C": 0})
        self.assertEqual(row["areas_cubiertas_auto"], 2)
        self.assertAlmostEqual(row["area_coverage_rate_auto"], 2 / 3)
        self.assertAlmostEqual(row["course_coverage_rate_auto"], 1.0)
        self.assertAlmostEqual(row["jaccard_areas"], 1.0)
        self.assertAlmostEqual(row["coverage_f1_areas"], 1.0)

    def test_min_courses_excludes_singletons(self):
        progs = ["P"] * 5
        labels = ["A", "A", "A", "A", "B"]
        preds = list(labels)
        rows = cm.program_coverage(progs, labels, preds, self.AREAS, min_courses=2)
        row = rows[0]
        # Solo el área A (4 asignaturas) alcanza el mínimo de 2.
        self.assertEqual(row["areas_cubiertas_auto"], 1)
        self.assertAlmostEqual(row["area_coverage_rate_auto"], 1 / 3)
        # 4 de 5 asignaturas caen en áreas cubiertas: 0.8 no es múltiplo de 1/3.
        self.assertAlmostEqual(row["course_coverage_rate_auto"], 4 / 5)
        self.assertNotAlmostEqual(
            row["course_coverage_rate_auto"],
            round(row["course_coverage_rate_auto"] * 3) / 3,
        )

    def test_auto_vs_label_disagreement(self):
        progs = ["P"] * 4
        labels = ["A", "A", "B", "B"]
        preds = ["A", "B", "B", "C"]
        rows = cm.program_coverage(progs, labels, preds, self.AREAS, min_courses=1)
        row = rows[0]
        # Etiqueta cubre {A, B} (2/3); automático cubre {A, B, C} (3/3).
        self.assertAlmostEqual(row["area_coverage_rate_label"], 2 / 3)
        self.assertAlmostEqual(row["area_coverage_rate_auto"], 3 / 3)
        self.assertAlmostEqual(row["abs_error_area_coverage"], 1 / 3)
        self.assertAlmostEqual(row["jaccard_areas"], 2 / 3)
        self.assertAlmostEqual(row["coverage_f1_areas"], 0.8)

    def test_summarize_program_coverage(self):
        progs = ["P"] * 3 + ["Q"] * 3
        labels = ["A", "A", "B", "A", "B", "C"]
        preds = ["A", "B", "B", "A", "B", "C"]
        rows = cm.program_coverage(progs, labels, preds, self.AREAS)
        summary = cm.summarize_program_coverage(rows)
        self.assertEqual(summary["n_programas"], 2)
        self.assertIn("jaccard_areas", summary)
        summary_empty = cm.summarize_program_coverage([])
        self.assertEqual(summary_empty["n_programas"], 0)


# ---------------------------------------------------------------------------
# Cobertura de ofertas (asignatura vs. cada aviso)
# ---------------------------------------------------------------------------
@unittest.skipUnless(HAVE_CORE, f"requiere numpy/scikit-learn ({CORE_ERROR})")
class TestOfferCoverage(unittest.TestCase):
    def test_offer_covered_by_single_course_not_by_average(self):
        # Dos cursos ortogonales; cada aviso está alineado con uno de ellos.
        progs = ["P", "P"]
        cos = np.array([[1.0, 0.0], [0.0, 1.0]])
        rows = cm.offer_coverage(progs, cos, ["o1", "o2"], threshold=0.9)
        row = rows[0]
        self.assertEqual(row["avisos_cubiertos"], 2)
        self.assertAlmostEqual(row["offer_coverage_rate"], 1.0)
        # El vector promedio ([0.5, 0.5]) tendría cos = 0.707 < 0.9 con cada aviso,
        # por lo que el método anterior (promedio de la malla) NO los cubriría.
        promedio = np.array([0.5, 0.5])
        cos_promedio = promedio[0] / np.linalg.norm(promedio)
        self.assertLess(cos_promedio, 0.9)
        self.assertEqual(row["asignaturas_mejor_match"], 2)
        self.assertAlmostEqual(row["course_match_rate"], 1.0)

    def test_offer_below_threshold_not_covered(self):
        progs = ["P", "P"]
        cos = np.array([[0.5, 0.0], [0.0, 0.6]])
        rows = cm.offer_coverage(progs, cos, ["o1", "o2"], threshold=0.9)
        row = rows[0]
        self.assertEqual(row["avisos_cubiertos"], 0)
        self.assertAlmostEqual(row["offer_coverage_rate"], 0.0)

    def test_min_courses_requires_several_matches(self):
        progs = ["P", "P"]
        cos = np.array([[1.0, 0.0], [1.0, 0.0]])
        rows = cm.offer_coverage(progs, cos, ["o1", "o2"], threshold=0.9, min_courses=2)
        row = rows[0]
        # o1 tiene 2 asignaturas que lo cubren; o2 ninguna.
        self.assertEqual(row["avisos_cubiertos"], 1)


# ---------------------------------------------------------------------------
# Determinismo de los cargadores (alineación etiqueta ↔ embeddings)
# ---------------------------------------------------------------------------
@unittest.skipUnless(HAVE_DATA, f"requiere pandas y DB ({DATA_ERROR})")
class TestLoaderOrder(unittest.TestCase):
    def test_taxonomia_order_is_deterministic(self):
        df = data_loader.load_taxonomia(DB_PATH)
        codes = df["codigo"].tolist()
        self.assertEqual(len(codes), 23)
        self.assertEqual(codes, sorted(codes))

    def test_asignaturas_order_is_deterministic(self):
        df = data_loader.load_asignaturas(DB_PATH)
        ids = df["id"].tolist()
        self.assertEqual(len(ids), 746)
        self.assertEqual(ids, sorted(ids))


if __name__ == "__main__":
    unittest.main()
