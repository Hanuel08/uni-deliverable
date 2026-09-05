"""Generación y manipulación de documentos .docx con python-docx.

Los documentos se generan a partir de la plantilla configurada para
conservar estilos, márgenes, encabezados y pies de página.

La portada se detecta por posición: los primeros seis párrafos no vacíos
son, en orden: título, autor, institución, materia, profesor y fecha.
Todo lo que sigue puede ser contenido de ejemplo de la plantilla y se
elimina; si el primer párrafo sobrante se llama 'Mandato', se reutiliza
como título de la página de instrucciones conservando su estilo.

Compatible con dos tipos de plantilla:
- De una sección (el sectPr final del cuerpo lleva el footer).
- Multi-sección (la portada termina en un párrafo con salto de sección).
"""

import copy
import shutil
from dataclasses import dataclass
from itertools import count
from pathlib import Path

from docx import Document
from docx.oxml.ns import qn


@dataclass
class DatosPortada:
    titulo: str
    autor: str
    institucion: str
    materia: str
    profesor: str
    fecha: str  # línea completa, ej.: 'Santo Domingo, 31 de agosto de 2026'


def _set_text(parrafo, texto: str) -> None:
    """Reemplaza el texto del párrafo conservando el formato del primer run."""
    if parrafo.runs:
        parrafo.runs[0].text = texto
        for run in parrafo.runs[1:]:
            run.text = ""
    else:
        parrafo.add_run(texto)


def _campos_portada(doc: Document) -> list:
    return [p for p in doc.paragraphs if p.text.strip()]


_TITULO_MANDATO = "Mandato / instrucciones de la actividad"


def _texto_de_elemento(el) -> str:
    return "".join(t.text or "" for t in el.findall(".//" + qn("w:t")))


def _extraer_sectpr_portada(doc: Document):
    """Devuelve una copia del sectPr de la primera sección, si existe."""
    body = doc.element.body
    for hijo in body.iterchildren():
        if hijo.tag == qn("w:p"):
            pPr = hijo.find(qn("w:pPr"))
            if pPr is not None:
                sectPr = pPr.find(qn("w:sectPr"))
                if sectPr is not None:
                    return copy.deepcopy(sectPr)
    return None


def _capturar_sectpr_final(doc: Document):
    """sectPr que regirá el documento final.

    Se prefiere el de nivel cuerpo: es el de la última sección y el que lleva
    las referencias de encabezado/pie (el footer con nombre e ID del usuario).
    """
    cuerpo = doc.element.body.find(qn("w:sectPr"))
    if cuerpo is not None:
        return copy.deepcopy(cuerpo)
    return _extraer_sectpr_portada(doc)


def _quitar_sectpr(parrafo_el) -> None:
    pPr = parrafo_el.find(qn("w:pPr"))
    if pPr is not None:
        sect = pPr.find(qn("w:sectPr"))
        if sect is not None:
            pPr.remove(sect)


def _anteponer_salto_pagina(parrafo) -> None:
    """Inserta un salto de página como primer run del párrafo.

    Así el título empieza la página siguiente sin agregar una línea vacía
    al final de la portada.
    """
    p = parrafo._p
    run_el = p.makeelement(qn("w:r"), {})
    br = p.makeelement(qn("w:br"), {qn("w:type"): "page"})
    run_el.append(br)
    pPr = p.find(qn("w:pPr"))
    p.insert(list(p).index(pPr) + 1 if pPr is not None else 0, run_el)


def _limpiar_tras_portada(doc: Document, frontera_el):
    """Elimina el contenido sobrante después del último campo de portada.

    - Conserva los párrafos vacíos contiguos (espaciado del diseño).
    - Si el primer contenido es un párrafo 'Mandato', lo reutiliza como
      título de instrucciones conservando su estilo.
    - Devuelve el párrafo de título reutilizado, o None.
    """
    from docx.text.paragraph import Paragraph

    body = doc.element.body
    hijos = list(body.iterchildren())
    try:
        indice = hijos.index(frontera_el)
    except ValueError:
        return None

    titulo = None
    borrar_resto = False
    for el in hijos[indice + 1:]:
        if borrar_resto:
            body.remove(el)
            continue
        if el.tag != qn("w:p"):
            borrar_resto = True  # tablas u otros objetos: fuera
            body.remove(el)
            continue
        _quitar_sectpr(el)
        texto = _texto_de_elemento(el).strip()
        if not texto:
            continue  # espaciado del diseño: se conserva
        borrar_resto = True
        if titulo is None and texto.casefold() == "mandato":
            titulo = Paragraph(el, doc)
            _set_text(titulo, _TITULO_MANDATO)
            _anteponer_salto_pagina(titulo)
        else:
            body.remove(el)
    return titulo


def _agregar_bloque_mandato(doc: Document, titulo, instrucciones: str | None):
    if titulo is None:
        try:
            titulo = doc.add_paragraph(style="Heading 1")
        except KeyError:
            titulo = doc.add_paragraph()
        titulo.add_run(_TITULO_MANDATO)
        _anteponer_salto_pagina(titulo)

    if instrucciones:
        for linea in instrucciones.splitlines():
            doc.add_paragraph(linea)


def _cerrar_cuerpo(doc: Document, sect_final) -> None:
    """Deja exactamente un sectPr final; jamás deja el documento sin él."""
    body = doc.element.body
    existente = body.find(qn("w:sectPr"))
    if sect_final is None:
        return  # conservar el que ya tenga la plantilla
    if existente is not None:
        body.replace(existente, sect_final)
    else:
        body.append(sect_final)


def crear_plantilla_basica(ruta) -> None:
    """Plantilla mínima de respaldo si el usuario no tiene ninguna."""
    doc = Document()
    doc.save(str(ruta))


def generar_documento(
    ruta_plantilla,
    datos: DatosPortada,
    instrucciones: str | None,
    ruta_salida,
) -> None:
    doc = Document(str(ruta_plantilla))
    sect_final = _capturar_sectpr_final(doc)

    valores = [
        datos.titulo,
        datos.autor,
        datos.institucion,
        datos.materia,
        datos.profesor,
        datos.fecha,
    ]
    campos = _campos_portada(doc)
    for parrafo, texto in zip(campos, valores):
        _set_text(parrafo, texto)

    if len(campos) >= len(valores):
        titulo_mandato = _limpiar_tras_portada(doc, campos[len(valores) - 1]._p)
    else:
        # Plantilla sin portada completa: no hay nada que recortar con
        # seguridad; los campos faltantes se agregan al final.
        for texto in valores[len(campos):]:
            doc.add_paragraph(texto)
        titulo_mandato = None

    _agregar_bloque_mandato(doc, titulo_mandato, instrucciones)
    _cerrar_cuerpo(doc, sect_final)

    salida = Path(ruta_salida)
    salida.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(salida))


def actualizar_titulo(ruta_docx, titulo_anterior: str, titulo_nuevo: str) -> bool:
    """Actualiza el título en la portada de un documento existente."""
    doc = Document(str(ruta_docx))
    campos = _campos_portada(doc)
    if not campos or campos[0].text.strip() != titulo_anterior.strip():
        return False
    _set_text(campos[0], titulo_nuevo)
    doc.save(str(ruta_docx))
    return True


def ruta_libre(destino):
    """Devuelve una ruta no ocupada; agrega -2, -3... ante colisiones."""
    destino.parent.mkdir(parents=True, exist_ok=True)
    if not destino.exists():
        return destino
    base, sufijo = destino.stem, destino.suffix
    for n in count(2):
        candidata = destino.with_name(f"{base}-{n}{sufijo}")
        if not candidata.exists():
            return candidata
    return destino  # inalcanzable; satisface al analizador


def mover_documento(viejo, nuevo) -> object:
    """Renombra un .docx sin sobrescribir nada existente.

    Si `nuevo` es relativo, se interpreta respecto al directorio de `viejo`.
    Devuelve la ruta final efectiva.
    """
    viejo_p = Path(viejo)
    nuevo_p = Path(nuevo)
    if not nuevo_p.is_absolute():
        nuevo_p = viejo_p.parent / nuevo_p
    nuevo_p = ruta_libre(nuevo_p)
    shutil.move(str(viejo_p), str(nuevo_p))
    return nuevo_p
