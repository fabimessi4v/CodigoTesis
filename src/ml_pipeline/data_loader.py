"""Capa de acceso a datos: carga del corpus estructurado desde SQLite.

Expone funciones que devuelven ``pandas.DataFrame`` listos para alimentar las
etapas de embeddings y agrupamiento. El esquema corresponde a
``src/database/schema.sql``.

Todas las consultas usan un ``ORDER BY`` explícito para que el orden de las
filas sea determinista y coincida con el orden de los embeddings generados
(reproducibilidad de la alineación asignatura ↔ área ↔ aviso).
"""

import sqlite3

import pandas as pd


def _connect(db_path):
    return sqlite3.connect(str(db_path))


def load_asignaturas(db_path):
    """Asignaturas de las 16 mallas con su etiqueta *ground truth* ACM."""
    conn = _connect(db_path)
    df = pd.read_sql_query(
        """
        SELECT a.id, a.programa_id, a.nombre, a.periodo,
               a.codigo_acm, t.nombre_es AS area_acm
        FROM asignaturas a
        JOIN taxonomia_acm t ON a.codigo_acm = t.codigo
        ORDER BY a.id
        """,
        conn,
    )
    conn.close()
    return df


def load_perfiles(db_path):
    """Perfiles de egreso oficiales declarados por cada programa."""
    conn = _connect(db_path)
    df = pd.read_sql_query(
        """
        SELECT id AS programa_id, nombre_carrera, perfil_egreso_oficial
        FROM programas
        ORDER BY id
        """,
        conn,
    )
    conn.close()
    return df


def load_taxonomia(db_path):
    """Áreas de conocimiento (Knowledge Areas) del estándar ACM/IEEE."""
    conn = _connect(db_path)
    df = pd.read_sql_query(
        """
        SELECT codigo, nombre_es, nombre_en, alcance_tematico
        FROM taxonomia_acm
        ORDER BY codigo
        """,
        conn,
    )
    conn.close()
    return df


def load_ofertas(db_path):
    """Ofertas laborales de LinkedIn (mundo TI y No-TI)."""
    conn = _connect(db_path)
    df = pd.read_sql_query(
        """
        SELECT id, titulo, empresa, sector, rol_categoria, descripcion_completa
        FROM ofertas_laborales
        ORDER BY id
        """,
        conn,
    )
    conn.close()
    return df
