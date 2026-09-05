import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from uni.parser import parse  # noqa: E402

FIXTURE = Path(__file__).parent / "fixtures" / "blackboard_matematica.txt"


def parse_fixture():
    return parse(FIXTURE.read_text(encoding="utf-8"))


def test_cantidad_de_actividades():
    acts = parse_fixture()
    # 14 actividades numeradas + Trabajo Final
    assert len(acts) == 15


def test_recursos_ignorados():
    acts = parse_fixture()
    nombres = [a.nombre_original for a in acts]
    # nombres que solo existen como Recursos en el fixture
    assert "Conceptos de conjunto" not in nombres
    assert "Pertenencia" not in nombres
    assert "Vídeo. Concepto de Razón" not in nombres
    # todas las actividades numeradas tienen unidad y numero válidos
    for a in acts:
        if not a.es_trabajo_final:
            assert a.unidad is not None and a.numero is not None


def test_actividad_basica_con_nombre_y_fecha():
    acts = parse_fixture()
    a = next(
        x for x in acts if x.unidad == 4 and x.numero == 3
    )
    assert a.tipo == "Entregable"
    assert a.nombre_original == "Esquematizar"
    assert str(a.fecha_entrega) == "2026-08-31"


def test_actividad_sin_nombre():
    acts = parse_fixture()
    a = next(x for x in acts if x.unidad == 1 and x.numero == 2)
    assert a.tipo == "Entregable"
    assert a.nombre_original is None


def test_tipo_al_final_del_encabezado():
    acts = parse_fixture()
    a = next(x for x in acts if x.unidad == 1 and x.numero == 3 and x.tipo == "Autocorregible")
    assert a.nombre_original == "Introducción a La Lógica"


def test_mismo_numero_distinto_tipo_coexisten():
    acts = parse_fixture()
    u1a3 = [x for x in acts if x.unidad == 1 and x.numero == 3]
    tipos = sorted(x.tipo for x in u1a3)
    assert tipos == ["Autocorregible", "Entregable"]


def test_typo_entregar_se_canoniza():
    acts = parse_fixture()
    a = next(x for x in acts if x.unidad == 3 and x.numero == 2)
    assert a.tipo == "Entregable"
    assert a.nombre_original == "Resolución de Problemas"


def test_actividad_sin_tipo():
    acts = parse_fixture()
    a = next(x for x in acts if x.unidad == 3 and x.numero == 1)
    assert a.tipo == ""
    assert a.nombre_original == "Expresiones Algebraicas"


def test_trabajo_final_sin_unidad():
    acts = parse_fixture()
    tf = [x for x in acts if x.es_trabajo_final]
    assert len(tf) == 1
    assert tf[0].tipo == "Trabajo Final"
    assert str(tf[0].fecha_entrega) == "2026-08-31"


def test_instrucciones_extraidas():
    acts = parse_fixture()
    a = next(x for x in acts if x.unidad == 1 and x.numero == 3 and x.tipo == "Autocorregible")
    assert a.instrucciones
    assert "Ejercicio autocorregible" in a.instrucciones
    assert "dos intentos" in a.instrucciones


def test_ruido_filtrado():
    acts = parse_fixture()
    u5a1 = next(x for x in acts if x.unidad == 5)
    # tras la fecha solo hay líneas de ruido ("Completado", contadores, etc.)
    assert u5a1.instrucciones is None
    for a in acts:
        if a.instrucciones:
            assert "Marcar como completado" not in a.instrucciones
            assert "Fecha de entrega" not in a.instrucciones
            assert "de 12 completados" not in a.instrucciones


def test_texto_antes_de_la_primera_actividad_ignorado():
    texto = "VIRTUAL-MATEMÁTICA BÁSICA I-LUNES-MATUTINO\nContenido del curso\n" \
        "Unidad 1. Actividad 1. Entregable. Prueba\nFecha de entrega: 1/9/26 23:58\n"
    acts = parse(texto)
    assert len(acts) == 1
    assert acts[0].nombre_original == "Prueba"


def test_import_repetido_es_idempotente_a_nivel_parser():
    texto = FIXTURE.read_text(encoding="utf-8")
    primera = parse(texto)
    segunda = parse(texto)
    assert primera == segunda


def test_unica_actividad_simple():
    texto = (
        "Unidad 2. Actividad 1. Entregable. Expresión de Conjuntos\n"
        "Fecha de entrega: 22/8/26 23:58 (UTC-4)\n"
    )
    acts = parse(texto)
    assert len(acts) == 1
    assert acts[0].unidad == 2
    assert acts[0].numero == 1
    assert acts[0].tipo == "Entregable"
    assert acts[0].nombre_original == "Expresión de Conjuntos"
    assert str(acts[0].fecha_entrega) == "2026-08-22"


def test_sin_fecha_no_rompe():
    texto = "Unidad 5. Actividad 2. Tarea. Ensayo Final\nSin fecha visible aquí\n"
    acts = parse(texto)
    assert len(acts) == 1
    assert acts[0].tipo == "Tarea"
    assert acts[0].fecha_entrega is None
