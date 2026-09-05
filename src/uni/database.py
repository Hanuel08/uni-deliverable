"""SQLite: conexión, esquema y consultas.

Cada materia tiene su propia base `materia.db`. La identidad de una
actividad es (unidad, numero, tipo); el nombre del archivo no identifica nada.
"""

import sqlite3
from datetime import datetime
from pathlib import Path

_SCHEMA = """
CREATE TABLE IF NOT EXISTS materias (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  nombre TEXT NOT NULL,
  profesor TEXT NOT NULL,
  fecha_final TEXT,
  slug TEXT NOT NULL UNIQUE,
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS actividades (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  unidad INTEGER,
  numero INTEGER,
  tipo TEXT NOT NULL DEFAULT '',
  nombre_original TEXT,
  nombre_actual TEXT NOT NULL,
  fecha_entrega TEXT,
  archivo TEXT,
  instrucciones TEXT,
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  updated_at TEXT,
  UNIQUE(unidad, numero, tipo)
);
"""

_CAMPOS_ACTIVIDAD = {
    "unidad", "numero", "tipo", "nombre_original", "nombre_actual",
    "fecha_entrega", "archivo", "instrucciones",
}


def conectar(ruta: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(ruta)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    inicializar(conn)
    return conn


def inicializar(conn: sqlite3.Connection) -> None:
    conn.executescript(_SCHEMA)
    conn.commit()


# --- materias -----------------------------------------------------------

def guardar_materia(
    conn: sqlite3.Connection,
    nombre: str,
    profesor: str,
    fecha_final: str | None,
    slug: str,
) -> int:
    cur = conn.execute(
        "INSERT INTO materias (nombre, profesor, fecha_final, slug) VALUES (?, ?, ?, ?)",
        (nombre, profesor, fecha_final, slug),
    )
    conn.commit()
    return cur.lastrowid


def obtener_materia(conn: sqlite3.Connection) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM materias LIMIT 1").fetchone()


def actualizar_materia(conn: sqlite3.Connection, campos: dict) -> None:
    validos = {k: v for k, v in campos.items()
               if k in {"nombre", "profesor", "fecha_final"}}
    if not validos:
        return
    asignaciones = ", ".join(f"{c} = ?" for c in validos)
    conn.execute(
        f"UPDATE materias SET {asignaciones}", tuple(validos.values())
    )
    conn.commit()


# --- actividades --------------------------------------------------------

def _fila_a_actividad(fila: sqlite3.Row | None):
    from .models import Actividad

    if fila is None:
        return None
    return Actividad(
        id=fila["id"],
        unidad=fila["unidad"],
        numero=fila["numero"],
        tipo=fila["tipo"],
        nombre_original=fila["nombre_original"],
        nombre_actual=fila["nombre_actual"],
        fecha_entrega=fila["fecha_entrega"],
        archivo=fila["archivo"],
        instrucciones=fila["instrucciones"],
    )


def insertar_actividad(
    conn: sqlite3.Connection,
    unidad: int | None,
    numero: int | None,
    tipo: str,
    nombre_original: str | None,
    nombre_actual: str,
    fecha_entrega: str | None,
    archivo: str | None,
    instrucciones: str | None,
) -> int:
    cur = conn.execute(
        """INSERT INTO actividades
           (unidad, numero, tipo, nombre_original, nombre_actual,
            fecha_entrega, archivo, instrucciones)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (unidad, numero, tipo, nombre_original, nombre_actual,
         fecha_entrega, archivo, instrucciones),
    )
    conn.commit()
    return cur.lastrowid


def buscar_actividad(
    conn: sqlite3.Connection, unidad: int | None, numero: int | None, tipo: str
):
    # 'IS' compara correctamente con NULL (Trabajo Final).
    fila = conn.execute(
        """SELECT * FROM actividades
           WHERE unidad IS ? AND numero IS ? AND tipo IS ?""",
        (unidad, numero, tipo),
    ).fetchone()
    return _fila_a_actividad(fila)


def obtener_actividad(conn: sqlite3.Connection, actividad_id: int):
    fila = conn.execute(
        "SELECT * FROM actividades WHERE id = ?", (actividad_id,)
    ).fetchone()
    return _fila_a_actividad(fila)


def listar_actividades(conn: sqlite3.Connection) -> list:
    filas = conn.execute(
        """SELECT * FROM actividades
           ORDER BY (unidad IS NULL), unidad, numero, tipo"""
    ).fetchall()
    return [_fila_a_actividad(f) for f in filas]


def actualizar_actividad(conn: sqlite3.Connection, actividad_id: int, campos: dict) -> None:
    validos = {k: v for k, v in campos.items() if k in _CAMPOS_ACTIVIDAD}
    validos["updated_at"] = datetime.now().isoformat(timespec="seconds")
    asignaciones = ", ".join(f"{c} = ?" for c in validos)
    conn.execute(
        f"UPDATE actividades SET {asignaciones} WHERE id = ?",
        tuple(validos.values()) + (actividad_id,),
    )
    conn.commit()
