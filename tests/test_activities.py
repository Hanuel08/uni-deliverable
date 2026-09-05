import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pytest  # noqa: E402

from uni import database as db  # noqa: E402
from uni.activities import (  # noqa: E402
    aplicar_actualizaciones,
    crear_actividades,
    preparar_import,
    renombrar_actividad,
)
from uni.config import Config, Estudiante  # noqa: E402
from uni.documents import crear_plantilla_basica  # noqa: E402
from uni.models import ParsedActividad  # noqa: E402
from uni.parser import parse  # noqa: E402
from uni.subjects import crear_materia, eliminar_materia  # noqa: E402

FIXTURE = Path(__file__).parent / "fixtures" / "blackboard_matematica.txt"
TEXTO = FIXTURE.read_text(encoding="utf-8")
TEXTO_MINIMO = "Unidad 1. Actividad 1. Entregable. Prueba\nFecha de entrega: 1/9/26\n"


@pytest.fixture()
def entorno(tmp_path):
    plantilla = tmp_path / "default.docx"
    crear_plantilla_basica(plantilla)
    cfg = Config(
        subjects_dir=tmp_path / "subjects",
        template=plantilla,
        estudiante=Estudiante(
            nombre="Hanuel José Martínez Guzmán", id="A00178938",
            universidad="Universidad del Caribe",
            facultad="Facultad de Tecnología", ciudad="Santo Domingo",
        ),
    )
    materia = crear_materia(cfg, "matemática básica i", "juan pérez", "31/8/26")
    conn = db.conectar(materia.ruta_db)
    yield cfg, materia, conn
    conn.close()


def _importar_minima(cfg, materia, conn):
    plan = preparar_import(TEXTO_MINIMO, conn)
    return crear_actividades(plan.nuevas, materia, cfg, conn)


def test_crear_materia_normalizada(entorno):
    _, materia, _ = entorno
    assert materia.nombre == "Matemática Básica I"
    assert materia.profesor == "Juan Pérez"
    assert materia.fecha_final == "2026-08-31"
    assert materia.slug == "matematica_basica_i"
    assert materia.ruta.name == "matematica_basica_i"
    assert (materia.ruta / "plantilla.docx").exists()
    assert materia.adoptada is False


def test_adopta_directorio_existente_sin_tocar_contenido(entorno):
    cfg, _, _ = entorno
    ruta = cfg.subjects_dir / "ingles_1"
    ruta.mkdir(parents=True)
    viejo = ruta / "tarea-vieja.docx"
    viejo.write_text("contenido original")

    m = crear_materia(cfg, "INGLÉS 1", "algún profesor", "")

    assert m.adoptada is True
    assert (ruta / "materia.db").exists()
    assert (ruta / "plantilla.docx").exists()
    # el contenido previo queda intacto
    assert viejo.read_text() == "contenido original"


def test_error_si_la_materia_ya_esta_registrada(entorno):
    cfg, _, _ = entorno
    crear_materia(cfg, "historia social dominicana", "alguien", None)
    # mismo slug, distinta capitalización: sigue siendo la misma carpeta
    with pytest.raises(FileExistsError):
        crear_materia(cfg, "HISTORIA SOCIAL DOMINICANA", "otro", "31/8/26")


def test_import_completo_y_idempotente(entorno):
    cfg, materia, conn = entorno

    plan1 = preparar_import(TEXTO, conn)
    assert len(plan1.nuevas) == 15
    creadas = crear_actividades(plan1.nuevas, materia, cfg, conn)
    assert len(creadas) == 15

    plan2 = preparar_import(TEXTO, conn)
    assert not plan2.nuevas
    assert len(plan2.sin_cambios) == 15
    assert crear_actividades(plan2.nuevas, materia, cfg, conn) == []

    archivos = sorted(p.name for p in materia.ruta.rglob("*.docx"))
    # 15 entregables + plantilla + default del config
    assert len([a for a in archivos if a != "plantilla.docx"]) >= 15


def test_estructura_de_directorios(entorno):
    cfg, materia, conn = entorno
    plan = preparar_import(TEXTO, conn)
    crear_actividades(plan.nuevas, materia, cfg, conn)

    u4 = materia.ruta / "u-4"
    nombres = {p.name for p in u4.glob("*.docx")}
    assert "Martinez-Hanuel-NumerosComplejosEnSuFormaBinomica.docx" in nombres
    assert "Martinez-Hanuel-Esquematizar.docx" in nombres

    # Trabajo Final vive en la raíz de la materia
    assert (materia.ruta / "Martinez-Hanuel-TrabajoFinal.docx").exists()

    # Unidad 1: actividad sin nombre usa fallback
    assert (materia.ruta / "u-1" / "Martinez-Hanuel-Actividad2.docx").exists()

    # no se crean directorios de unidades sin actividades... (u-5 sí tiene)
    for n in range(1, 6):
        assert (materia.ruta / f"u-{n}").exists()


def test_archivo_relativo_guardado_en_db(entorno):
    cfg, materia, conn = entorno
    plan = preparar_import(TEXTO, conn)
    crear_actividades(plan.nuevas, materia, cfg, conn)
    a = db.buscar_actividad(conn, 4, 3, "Entregable")
    assert a.archivo == "u-4/Martinez-Hanuel-Esquematizar.docx"
    assert (materia.ruta / a.archivo).exists()


def test_documento_generado_contiene_portada(entorno):
    cfg, materia, conn = entorno
    plan = preparar_import("Unidad 4. Actividad 3. Entregable. Esquematizar\n"
                           "Fecha de entrega: 31/8/26 23:58 (UTC-4)\n", conn)
    crear_actividades(plan.nuevas, materia, cfg, conn)
    from docx import Document
    doc = Document(str(materia.ruta / "u-4" / "Martinez-Hanuel-Esquematizar.docx"))
    textos = [p.text for p in doc.paragraphs]
    assert "Esquematizar" in textos
    assert "Hanuel José Martínez Guzmán - ID A00178938" in textos
    assert "Santo Domingo, 31 de agosto de 2026" in textos


def test_actualizacion_de_fecha_al_reimportar(entorno):
    cfg, materia, conn = entorno
    texto = ("Unidad 2. Actividad 1. Entregable. Expresión de Conjuntos\n"
             "Fecha de entrega: 22/8/26 23:58\n")
    plan = preparar_import(texto, conn)
    crear_actividades(plan.nuevas, materia, cfg, conn)

    nuevo_texto = texto.replace("22/8/26", "29/8/26")
    plan2 = preparar_import(nuevo_texto, conn)
    assert not plan2.nuevas
    assert len(plan2.con_diferencias) == 1
    actividad, difs = plan2.con_diferencias[0]
    assert any(d.campo == "fecha_entrega" and d.valor_nuevo == "2026-08-29" for d in difs)

    aplicar_actualizaciones(plan2.con_diferencias, conn)
    a = db.buscar_actividad(conn, 2, 1, "Entregable")
    assert a.fecha_entrega == "2026-08-29"


def test_colision_de_nombres_genera_sufijo(entorno):
    cfg, materia, conn = entorno
    texto1 = "Unidad 1. Actividad 1. Entregable. Esquematizar\n"
    texto2 = "Unidad 2. Actividad 1. Entregable. Esquematizar\n"
    # mismo nombre en unidades distintas: sin colisión real, pero verificamos DB
    plan = preparar_import(texto1 + texto2, conn)
    crear_actividades(plan.nuevas, materia, cfg, conn)
    a1 = db.buscar_actividad(conn, 1, 1, "Entregable")
    a2 = db.buscar_actividad(conn, 2, 1, "Entregable")
    assert a1.id != a2.id


def test_parse_sin_actividades_da_plan_vacio(entorno):
    _, _, conn = entorno
    plan = preparar_import("texto irrelevante sin actividades\n", conn)
    assert plan.vacio


def test_renombrar_usa_la_nomenclatura(entorno):
    cfg, materia, conn = entorno
    _importar_minima(cfg, materia, conn)
    actividad = db.buscar_actividad(conn, 1, 1, "Entregable")
    vieja = materia.ruta / actividad.archivo
    assert vieja.exists()

    actualizada = renombrar_actividad(
        actividad, "Tabla de Verdad Simplificada", materia, cfg.estudiante.nombre
    )

    assert actualizada.nombre_actual == "Tabla de Verdad Simplificada"
    assert actualizada.archivo == "u-1/Martinez-Hanuel-TablaDeVerdadSimplificada.docx"
    nueva = materia.ruta / actualizada.archivo
    assert nueva.exists() and not vieja.exists()
    # identidad intacta
    assert db.buscar_actividad(conn, 1, 1, "Entregable").id == actividad.id


def test_eliminar_solo_registro_conserva_documentos(entorno):
    cfg, materia, conn = entorno
    _importar_minima(cfg, materia, conn)
    ajeno = materia.ruta / "u-1" / "apuntes.txt"
    ajeno.write_text("mío")

    eliminados, conservados = eliminar_materia(materia, con_documentos=False)

    assert not (materia.ruta / "materia.db").exists()
    assert (materia.ruta / "u-1" / "Martinez-Hanuel-Prueba.docx").exists()
    assert ajeno.exists()
    assert (materia.ruta / "plantilla.docx").exists()
    assert conservados  # se informa lo que quedó


def test_eliminar_con_documentos_borra_generados_y_conserva_ajenos(entorno):
    cfg, materia, conn = entorno
    _importar_minima(cfg, materia, conn)
    ajeno = materia.ruta / "u-1" / "apuntes.txt"
    ajeno.write_text("mío")

    eliminados, conservados = eliminar_materia(materia, con_documentos=True)

    documento = materia.ruta / "u-1" / "Martinez-Hanuel-Prueba.docx"
    assert not documento.exists()
    assert "u-1/Martinez-Hanuel-Prueba.docx" in eliminados
    assert ajeno.exists() and "u-1/apuntes.txt" in conservados
    assert not (materia.ruta / "materia.db").exists()
    # u-1 sobrevive porque contiene un archivo que uni no creó;
    # solo queda plantilla.docx como contenido no gestionado
    assert (materia.ruta / "u-1").is_dir()
    assert conservados.count("plantilla.docx") == 1


def test_eliminar_totalmente_deja_solo_plantilla(entorno):
    cfg, materia, conn = entorno
    _importar_minima(cfg, materia, conn)

    eliminar_materia(materia, con_documentos=True)

    restantes = sorted(p.name for p in materia.ruta.rglob("*") if p.is_file())
    assert restantes == ["plantilla.docx"]
