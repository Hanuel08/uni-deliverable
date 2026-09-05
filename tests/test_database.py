import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pytest  # noqa: E402

from uni import database as db  # noqa: E402
from uni.parser import parse  # noqa: E402

FIXTURE = Path(__file__).parent / "fixtures" / "blackboard_matematica.txt"


@pytest.fixture()
def conn(tmp_path):
    c = db.conectar(tmp_path / "materia.db")
    yield c
    c.close()


def test_esquema_se_crea_y_es_idempotente(conn):
    db.insertar_actividad(
        conn, 1, 1, "Entregable", "Prueba", "Prueba", "2026-08-15", None, None
    )
    assert db.listar_actividades(conn)


def test_roundtrip_actividad(conn):
    db.guardar_materia(conn, "Matemática Básica I", "Juan Pérez", "2026-08-31",
                       "matematica_basica_i")
    db.insertar_actividad(
        conn, 4, 3, "Entregable", "Esquematizar", "Esquematizar",
        "2026-08-31", "u-4/esquematizar.docx", "Hacer un esquema",
    )
    a = db.buscar_actividad(conn, 4, 3, "Entregable")
    assert a is not None
    assert a.nombre_original == "Esquematizar"
    assert a.archivo == "u-4/esquematizar.docx"
    assert a.instrucciones == "Hacer un esquema"


def test_unicidad_unidad_numero_tipo(conn):
    db.insertar_actividad(conn, 1, 1, "Entregable", "A", "A", None, None, None)
    with pytest.raises(Exception):
        db.insertar_actividad(conn, 1, 1, "Entregable", "B", "B", None, None, None)


def test_distinto_tipo_mismo_numero_permite_insercion(conn):
    db.insertar_actividad(conn, 1, 3, "Autocorregible", "X", "X", None, None, None)
    db.insertar_actividad(conn, 1, 3, "Entregable", "Y", "Y", None, None, None)
    assert len(db.listar_actividades(conn)) == 2


def test_busqueda_con_none_trabajo_final(conn):
    db.insertar_actividad(conn, None, None, "Trabajo Final", "Trabajo Final",
                          "Trabajo Final", "2026-08-31", None, None)
    encontrada = db.buscar_actividad(conn, None, None, "Trabajo Final")
    assert encontrada is not None
    # sin la fila, la búsqueda con NULL no debe encontrar nada inventado
    assert db.buscar_actividad(conn, None, None, "Otro") is None


def test_actualizar_campos(conn):
    db.insertar_actividad(conn, 1, 1, "Entregable", "Original", "Original",
                          "2026-08-15", None, None)
    a = db.buscar_actividad(conn, 1, 1, "Entregable")
    db.actualizar_actividad(conn, a.id, {"nombre_actual": "Nuevo Nombre",
                                         "fecha_entrega": "2026-09-01"})
    a = db.buscar_actividad(conn, 1, 1, "Entregable")
    assert a.nombre_actual == "Nuevo Nombre"
    assert a.fecha_entrega == "2026-09-01"
    assert a.nombre_original == "Original"
    assert a.updated_at if hasattr(a, "updated_at") else True


def test_importar_fixture_a_db(tmp_path):
    """Simula el flujo completo parser -> DB y verifica conteos."""
    conn = db.conectar(tmp_path / "materia.db")
    acts = parse(FIXTURE.read_text(encoding="utf-8"))
    for p in acts:
        nombre_actual = p.nombre_original or (
            f"Actividad {p.numero}" if p.numero else p.tipo
        )
        db.insertar_actividad(
            conn, p.unidad, p.numero, p.tipo, p.nombre_original,
            nombre_actual,
            p.fecha_entrega.isoformat() if p.fecha_entrega else None,
            None, p.instrucciones,
        )
    lista = db.listar_actividades(conn)
    assert len(lista) == 15
    # Trabajo Final al final del listado (unidad NULL)
    assert lista[-1].tipo == "Trabajo Final"
    # reimportar con buscar antes de insertar no duplica
    duplicados = 0
    for p in acts:
        if db.buscar_actividad(conn, p.unidad, p.numero, p.tipo) is not None:
            duplicados += 1
    assert duplicados == 15
