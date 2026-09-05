"""Normalización de nombres, slugs y fechas.

Todas las funciones son puras y deterministas.
"""

import re
import unicodedata
from datetime import date

MINUSCULAS = {
    "de", "del", "la", "el", "los", "las", "y", "e", "o", "u",
    "en", "a", "al", "un", "una", "para", "por", "con", "sobre",
}

ROMANOS = re.compile(r"^[IVXLC]+$", re.IGNORECASE)

_MESES_ES = [
    "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
]

_RE_MES_TEXTO = {mes: i + 1 for i, mes in enumerate(_MESES_ES)}

_RE_FECHA_BARRAS = re.compile(r"^(\d{1,2})[/\-](\d{1,2})[/\-](\d{2}|\d{4})$")
_RE_FECHA_ISO = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")
_RE_FECHA_TEXTO = re.compile(
    r"^(\d{1,2})\s+de\s+([a-záéíóú]+)(?:\s+de\s+(\d{2,4}))?$", re.IGNORECASE
)


def quitar_acentos(texto: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFKD", texto)
        if not unicodedata.combining(c)
    )


def _normalizar_palabra(palabra: str) -> str:
    if ROMANOS.fullmatch(palabra):
        return palabra.upper()
    return palabra.lower()


def normalizar_titulo(texto: str) -> str:
    """Normaliza nombres de materias y personas.

    'matemática básica i' -> 'Matemática Básica I'
    'JUAN PÉREZ'         -> 'Juan Pérez'

    Conserva acentos; los numerales romanos quedan en mayúscula.
    """
    palabras = re.findall(r"\S+", texto)
    resultado: list[str] = []
    for indice, palabra in enumerate(palabras):
        base = _normalizar_palabra(palabra)
        es_primera = indice == 0 or (indice > 0 and palabras[indice - 1].endswith((".", "¿", "¡")))
        if es_primera or base not in MINUSCULAS:
            base = base[0].upper() + base[1:]
        resultado.append(base)
    return " ".join(resultado)


def slugify(texto: str) -> str:
    """Convierte texto en slug ASCII para el sistema de archivos.

    'Matemática Básica I' -> 'matematica_basica_i'
    """
    sin_acentos = quitar_acentos(texto)
    minusculas = sin_acentos.lower()
    reemplazo = re.sub(r"[^a-z0-9]+", "_", minusculas)
    return re.sub(r"_+", "_", reemplazo).strip("_")


def pascal_case(texto: str) -> str:
    """Convierte texto en PascalCase ASCII apto para nombres de archivo.

    'Expresión de Conjuntos' -> 'ExpresionDeConjuntos'
    'Actividad 2'            -> 'Actividad2'
    """
    palabras = re.findall(r"[A-Za-z0-9]+", quitar_acentos(texto))
    return "".join(palabra[0].upper() + palabra[1:] for palabra in palabras)


def partes_identidad(nombre_completo: str) -> tuple[str, str]:
    """Extrae (primer_nombre, primer_apellido) de un nombre completo.

    Heurística para nombres hispanos: el último token es el segundo
    apellido, el penúltimo es el primero.

    'Hanuel José Martínez Guzmán' -> ('Hanuel', 'Martínez')
    'Juan Pérez'                  -> ('Juan', 'Pérez')
    """
    tokens = re.findall(r"\S+", nombre_completo or "")
    if not tokens:
        return "", ""
    primer_nombre = tokens[0]
    if len(tokens) >= 3:
        primer_apellido = tokens[-2]
    elif len(tokens) == 2:
        primer_apellido = tokens[-1]
    else:
        primer_apellido = ""
    return primer_nombre, primer_apellido


def nombre_archivo_entregable(
    titulo: str, nombre_estudiante: str = "", fallback: str = ""
) -> str:
    """Base del archivo de una entrega (sin extensión).

    Nomenclatura: PrimerApellido-PrimerNombre-NombreDeLaActividad,
    todo en PascalCase y sin acentos.

    ('Esquematizar', 'Hanuel José Martínez Guzmán')
        -> 'Martinez-Hanuel-Esquematizar'

    Sin estudiante queda solo la actividad; sin actividad usa fallback.
    """
    base_actividad = pascal_case(titulo) or pascal_case(fallback)
    if not base_actividad:
        return "Actividad"
    nombre, apellido = partes_identidad(nombre_estudiante)
    partes = [pascal_case(x) for x in (apellido, nombre) if x]
    partes.append(base_actividad)
    return "-".join(partes)


def parse_fecha(texto: str) -> date | None:
    """Acepta 31/8/26, 31/08/2026, 31-08-2026, 2026-08-31,
    '31 de agosto de 2026' o '31 de agosto'. Devuelve date o None."""
    if texto is None:
        return None
    limpio = texto.strip().lower()
    m = _RE_FECHA_ISO.match(limpio)
    if m:
        try:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            return None
    m = _RE_FECHA_BARRAS.match(limpio)
    if m:
        dia, mes, anio = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if anio < 100:
            anio += 2000
        try:
            return date(anio, mes, dia)
        except ValueError:
            return None
    m = _RE_FECHA_TEXTO.match(limpio)
    if m:
        mes_nombre = quitar_acentos(m.group(2))
        mes = _RE_MES_TEXTO.get(mes_nombre)
        if mes is None:
            return None
        anio_txt = m.group(3)
        anio = 2000 + int(anio_txt) if anio_txt and len(anio_txt) == 2 else (
            int(anio_txt) if anio_txt else date.today().year
        )
        try:
            return date(anio, mes, int(m.group(1)))
        except ValueError:
            return None
    return None


def fecha_a_iso(fecha: date | None) -> str | None:
    return fecha.isoformat() if fecha else None


def formato_es(fecha: date) -> str:
    """2026-08-31 -> '31 de agosto de 2026'"""
    return f"{fecha.day} de {_MESES_ES[fecha.month - 1]} de {fecha.year}"
