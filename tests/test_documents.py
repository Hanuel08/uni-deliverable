import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from docx import Document  # noqa: E402

from uni.documents import (  # noqa: E402
    DatosPortada,
    crear_plantilla_basica,
    generar_documento,
    mover_documento,
    ruta_libre,
    actualizar_titulo,
)

DATOS = DatosPortada(
    titulo="Esquematizar",
    autor="Hanuel José Martínez Guzmán - ID A00178938",
    institucion="Facultad de Tecnología, Universidad del Caribe",
    materia="Matemática Básica I",
    profesor="Juan Pérez",
    fecha="Santo Domingo, 31 de agosto de 2026",
)


def plantilla_simulada(ruta):
    """Imita una plantilla multi-sección: portada de 6 campos + sección
    extra con contenido demo y el footer del usuario en la última sección."""
    doc = Document()
    doc.add_paragraph("")  # espacio vertical de la portada
    doc.add_paragraph("Tipos de Trabajos Académicos")
    doc.add_paragraph("Hanuel José Martínez Guzmán")
    doc.add_paragraph("Escuela de Tecnología, Universidad del Caribe")
    doc.add_paragraph("Método del Trabajo Académico")
    doc.add_paragraph("Gilberto Francis Germán Valdéz")
    doc.add_paragraph("22 de noviembre de 2025")
    doc.add_section()
    doc.add_heading("Índice", level=1)
    doc.add_paragraph("contenido demo que debe desaparecer")
    doc.sections[-1].footer.paragraphs[0].text = "Hanuel José Martínez Guzmán | A00178938"
    doc.save(str(ruta))
    return ruta


def plantilla_una_seccion(ruta):
    """Réplica de la plantilla real del usuario: una sola sección con el
    footer, portada de 6 campos y contenido demo tras la fecha."""
    doc = Document()
    for _ in range(13):
        doc.add_paragraph("")
    doc.add_paragraph("Titulo")
    doc.add_paragraph("")
    doc.add_paragraph("")
    doc.add_paragraph("Hanuel José Martínez Guzmán - ID A00178938")
    doc.add_paragraph("Facultad de Tecnología, Universidad del Caribe")
    doc.add_paragraph("Materia")
    doc.add_paragraph("Profesor")
    for _ in range(7):
        doc.add_paragraph("")
    doc.add_paragraph("Santo Domingo, 00 de enero de 2000")
    parrafo_mandato = doc.add_paragraph("Mandato")
    parrafo_mandato.style = doc.styles["Normal"]
    doc.add_paragraph("")
    doc.add_paragraph("El origen de la sostenibilidad nace por la necesidad.")
    doc.sections[0].footer.paragraphs[0].text = "Hanuel José Martínez Guzmán | A00178938"
    doc.save(str(ruta))
    return ruta


def test_crear_plantilla_basica(tmp_path):
    p = tmp_path / "nueva.docx"
    crear_plantilla_basica(p)
    assert p.exists()
    Document(str(p))  # abre sin error


def test_generar_documento_desde_plantilla(tmp_path):
    plantilla = plantilla_simulada(tmp_path / "plantilla.docx")
    salida = tmp_path / "u-4" / "esquematizar.docx"
    generar_documento(plantilla, DATOS, "Hacer un esquema de conjuntos.", salida)

    assert salida.exists()
    doc = Document(str(salida))
    textos = [p.text for p in doc.paragraphs]

    assert textos.count("Esquematizar") >= 1
    assert "Hanuel José Martínez Guzmán - ID A00178938" in textos
    assert "Facultad de Tecnología, Universidad del Caribe" in textos
    assert "Matemática Básica I" in textos
    assert "Juan Pérez" in textos
    assert "Santo Domingo, 31 de agosto de 2026" in textos
    assert "Mandato / instrucciones de la actividad" in textos
    assert any("Hacer un esquema de conjuntos." == t for t in textos)
    # el contenido demo de la plantilla no debe sobrevivir
    assert not any("contenido demo" in t for t in textos)
    assert not any(t.strip() == "Índice" for t in textos)


def test_footer_de_la_plantilla_se_conserva(tmp_path):
    plantilla = plantilla_una_seccion(tmp_path / "p.docx")
    salida = tmp_path / "salida.docx"
    generar_documento(plantilla, DATOS, None, salida)
    doc = Document(str(salida))
    footer = "\n".join(p.text for p in doc.sections[0].footer.paragraphs)
    assert "A00178938" in footer


def test_plantilla_de_una_seccion_recorta_demo_y_reusa_mandato(tmp_path):
    plantilla = plantilla_una_seccion(tmp_path / "p.docx")
    salida = tmp_path / "salida.docx"
    generar_documento(plantilla, DATOS, "Analizar los conjuntos.", salida)

    doc = Document(str(salida))
    parrafos = doc.paragraphs
    textos = [p.text for p in parrafos]

    # el texto demo desaparece
    assert not any("sostenibilidad" in t for t in textos)
    # hay exactamente un título de mandato y reusa el párrafo de la plantilla
    assert textos.count("Mandato / instrucciones de la actividad") == 1

    # espaciado original intacto: 7 vacíos entre Profesor y la fecha,
    # y la fecha queda inmediatamente antes del título del mandato
    i_profesor = textos.index(DATOS.profesor)
    i_fecha = textos.index(DATOS.fecha)
    vacios = textos[i_profesor + 1:i_fecha]
    assert len(vacios) == 7 and all(v == "" for v in vacios)
    assert textos[i_fecha + 1] == "Mandato / instrucciones de la actividad"

    # el salto de página vive DENTRO del párrafo del título
    heading = parrafos[i_fecha + 1]
    brs = heading._p.findall(".//{http://schemas.openxmlformats.org/wordprocessingml/2006/main}br")
    assert any(b.get("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}type") == "page"
               for b in brs)

    # instrucciones justo después del título
    assert textos[i_fecha + 2] == "Analizar los conjuntos."


def test_sin_instrucciones_no_agrega_lineas_tras_mandato(tmp_path):
    plantilla = plantilla_una_seccion(tmp_path / "p.docx")
    salida = tmp_path / "salida.docx"
    generar_documento(plantilla, DATOS, None, salida)
    doc = Document(str(salida))
    textos = [p.text for p in doc.paragraphs]
    assert textos[-1] == "Mandato / instrucciones de la actividad"


def test_generar_sin_instrucciones_deja_seccion_vacia(tmp_path):
    plantilla = plantilla_simulada(tmp_path / "plantilla.docx")
    salida = tmp_path / "actividad.docx"
    generar_documento(plantilla, DATOS, None, salida)
    doc = Document(str(salida))
    textos = [p.text for p in doc.paragraphs]
    assert "Mandato / instrucciones de la actividad" in textos


def test_actualizar_titulo(tmp_path):
    plantilla = plantilla_simulada(tmp_path / "plantilla.docx")
    salida = tmp_path / "doc.docx"
    generar_documento(plantilla, DATOS, None, salida)
    ok = actualizar_titulo(salida, "Esquematizar", "Esquema de los tipos de conjuntos")
    assert ok
    doc = Document(str(salida))
    assert doc.paragraphs[1].text == "Esquema de los tipos de conjuntos"
    # título incorrecto: no cambia nada
    assert not actualizar_titulo(salida, "No Existe", "Otro")


def test_ruta_libre_con_colision(tmp_path):
    a = ruta_libre(tmp_path / "esquematizar.docx")
    a.touch()
    b = ruta_libre(tmp_path / "esquematizar.docx")
    b.touch()
    c = ruta_libre(tmp_path / "esquematizar.docx")
    assert a.name == "esquematizar.docx"
    assert b.name == "esquematizar-2.docx"
    assert c.name == "esquematizar-3.docx"


def test_mover_documento_no_sobrescribe(tmp_path):
    origen = tmp_path / "viejo.docx"
    origen.write_text("x")
    existente = tmp_path / "nuevo.docx"
    existente.write_text("y")
    final = mover_documento(origen, tmp_path / "nuevo.docx")
    assert final.name == "nuevo-2.docx"
    assert final.exists() and not origen.exists()
    assert existente.read_text() == "y"
