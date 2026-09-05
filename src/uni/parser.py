"""Parser determinista de contenido copiado desde Blackboard.

Estrategia escalonada:
1. Detectar encabezados de actividad (y fronteras: recursos, Trabajo Final).
2. Dividir la entrada en bloques.
3. Extraer metadatos (unidad, número, tipo, nombre original, fecha).
4. Extraer instrucciones filtrando el ruido típico de Blackboard.

Este módulo no toca el sistema de archivos ni la base de datos.
"""

import re
from datetime import date

from .models import ParsedActividad
from .normalizer import quitar_acentos

_RE_ACTIVIDAD = re.compile(
    r"^\s*Unidad\s+(\d+)\.\s*Actividad\s+(\d+)\.\s*(.*?)\s*$"
)

_RE_FRONTERA_UNIDAD = re.compile(r"^\s*Unidad\s+\d+\.")

_RE_TRABAJO_FINAL = re.compile(r"^\s*Trabajo\s+Final\s*$", re.IGNORECASE)

_RE_FECHA = re.compile(
    r"^\s*Fecha\s+de\s+entrega:\s*(\d{1,2})[/\-](\d{1,2})[/\-](\d{2,4})", re.IGNORECASE
)

_TIPOS_CANONICOS = {
    "entregable": "Entregable",
    "entregar": "Entregable",
    "autocorregible": "Autocorregible",
    "tarea": "Tarea",
}

# Ruido conocido de Blackboard; se ignora al extraer instrucciones.
_RUIDO = [
    r"^marcar como completado$",
    r"^completado$",
    r"^se marcara este elemento",
    r"^este elemento se marco",
    r"^solo puede marcar",
    r"^se cambiara el estado",
    r"^este elemento contiene otros elementos",
    r"^este modulo de aprendizaje esta vacio",
    r"^unase a un grupo",
    r"^\d+ de \d+ (completados|iniciados)$",
]

_RE_RUIDO = [
    re.compile(p, re.IGNORECASE) for p in map(quitar_acentos, _RUIDO)
]


def _es_ruido(linea: str) -> bool:
    limpia = quitar_acentos(linea.strip().lower())
    return any(rx.match(limpia) for rx in _RE_RUIDO)


def _canon_tipo(segmento: str) -> str | None:
    return _TIPOS_CANONICOS.get(quitar_acentos(segmento.strip().lower()))


def _parsear_cola(cola: str) -> tuple[str, str | None]:
    """Interpreta lo que sigue a 'Actividad N.' en el encabezado.

    Devuelve (tipo, nombre_original); cualquiera puede ser '' / None.
    """
    cola = cola.strip()
    while cola.endswith("."):
        cola = cola[:-1]
    if not cola:
        return "", None

    segmentos = [s.strip() for s in re.split(r"\.\s+", cola) if s.strip()]
    if not segmentos:
        return "", None

    if len(segmentos) == 1:
        tipo = _canon_tipo(segmentos[0])
        if tipo:
            return tipo, None
        return "", segmentos[0]

    indices_tipo = [i for i, s in enumerate(segmentos) if _canon_tipo(s)]
    if indices_tipo and indices_tipo[0] == 0:
        # 'Entregable. Esquematizar' -> tipo primero, nombre después
        return _canon_tipo(segmentos[0]), (". ".join(segmentos[1:]).strip() or None)
    if indices_tipo:
        # 'Introducción a La Lógica. Autocorregible' -> nombre antes, tipo al final
        i = indices_tipo[-1]
        nombre = ". ".join(segmentos[:i]).strip() or None
        return _canon_tipo(segmentos[i]), nombre

    return "", ". ".join(segmentos)


def _parsear_fecha(linea: str) -> date | None:
    m = _RE_FECHA.match(linea)
    if not m:
        return None
    dia, mes, anio = int(m.group(1)), int(m.group(2)), int(m.group(3))
    if anio < 100:
        anio += 2000
    try:
        return date(anio, mes, dia)
    except ValueError:
        return None


def parse(texto: str) -> list[ParsedActividad]:
    """Extrae actividades entregables de texto copiado de Blackboard.

    Los recursos ('Unidad N. Recurso N.') se ignoran como actividades,
    pero actúan como frontera entre bloques.
    """
    lineas = texto.splitlines()
    actividades: list[ParsedActividad] = []

    bloque_actual: dict | None = None  # {'parsed': ParsedActividad, 'instrucciones': []}

    def cerrar_bloque():
        nonlocal bloque_actual
        if bloque_actual is not None:
            instrucciones = "\n".join(bloque_actual["instrucciones"]).strip()
            bloque_actual["parsed"].instrucciones = instrucciones or None
            actividades.append(bloque_actual["parsed"])
            bloque_actual = None

    def abrir_bloque(parsed: ParsedActividad):
        nonlocal bloque_actual
        cerrar_bloque()
        bloque_actual = {"parsed": parsed, "instrucciones": []}

    for linea in lineas:
        m_actividad = _RE_ACTIVIDAD.match(linea)
        if m_actividad:
            unidad, numero = int(m_actividad.group(1)), int(m_actividad.group(2))
            tipo, nombre = _parsear_cola(m_actividad.group(3))
            abrir_bloque(ParsedActividad(
                unidad=unidad, numero=numero, tipo=tipo, nombre_original=nombre,
            ))
            continue

        if _RE_TRABAJO_FINAL.match(linea):
            abrir_bloque(ParsedActividad(
                unidad=None, numero=None, tipo="Trabajo Final",
                nombre_original="Trabajo Final",
            ))
            continue

        if bloque_actual is None:
            continue  # texto antes de la primera actividad

        if _RE_FRONTERA_UNIDAD.match(linea):
            # Recurso u otro encabezado de unidad: fin del bloque actual.
            cerrar_bloque()
            continue

        fecha = _parsear_fecha(linea)
        if fecha is not None:
            if bloque_actual["parsed"].fecha_entrega is None:
                bloque_actual["parsed"].fecha_entrega = fecha
            continue

        if linea.strip() and not _es_ruido(linea):
            bloque_actual["instrucciones"].append(linea.strip())

    cerrar_bloque()
    return actividades
