"""Creación y carga de materias."""

from dataclasses import dataclass
from pathlib import Path
import shutil

from . import database as db
from .config import Config
from .normalizer import normalizar_titulo, parse_fecha, slugify


@dataclass
class Materia:
    nombre: str
    profesor: str
    fecha_final: str | None  # ISO
    slug: str
    ruta: Path  # directorio de la materia
    adoptada: bool = False  # True si el directorio ya existía

    @property
    def ruta_db(self) -> Path:
        return self.ruta / "materia.db"

    @property
    def ruta_plantilla(self) -> Path:
        return self.ruta / "plantilla.docx"


def crear_materia(cfg: Config, nombre: str, profesor: str, fecha_final: str | None) -> Materia:
    """Crea el directorio, la base de datos y la plantilla local de una materia.

    Si el directorio ya existe (p. ej. carpetas de un flujo anterior), lo
    adopta en su sitio sin modificar su contenido: solo agrega materia.db y
    plantilla.docx si no están.
    """
    nombre_n = normalizar_titulo(nombre)
    profesor_n = normalizar_titulo(profesor)
    slug = slugify(nombre_n)
    if not slug:
        raise ValueError("El nombre de la materia no produce un nombre de carpeta válido.")

    fecha_iso = None
    if fecha_final:
        fecha = parse_fecha(fecha_final)
        if fecha is None:
            raise ValueError(f"No se entendió la fecha: {fecha_final!r}")
        fecha_iso = fecha.isoformat()

    ruta = cfg.subjects_dir / slug
    adoptada = False
    if ruta.exists():
        if not ruta.is_dir():
            raise FileExistsError(
                f"La ruta {ruta} existe y no es un directorio."
            )
        if (ruta / "materia.db").exists():
            raise FileExistsError(
                f"La materia '{nombre_n}' ya está creada en {ruta}. "
                "Ábrela con 'uni list' o 'uni edit'."
            )
        adoptada = True
    else:
        ruta.mkdir(parents=True)

    conn = db.conectar(ruta_db := ruta / "materia.db")
    try:
        db.guardar_materia(conn, nombre_n, profesor_n, fecha_iso, slug)
    finally:
        conn.close()

    if cfg.template.exists() and not (ruta / "plantilla.docx").exists():
        shutil.copy2(cfg.template, ruta / "plantilla.docx")

    return Materia(
        nombre=nombre_n,
        profesor=profesor_n,
        fecha_final=fecha_iso,
        slug=slug,
        ruta=ruta,
        adoptada=adoptada,
    )


def cargar_materia(ruta: Path) -> Materia | None:
    """Lee la metadata de una materia desde su materia.db."""
    ruta_db = ruta if ruta.is_file() else ruta / "materia.db"
    if not ruta_db.exists():
        return None
    conn = db.conectar(ruta_db)
    try:
        fila = db.obtener_materia(conn)
    finally:
        conn.close()
    if fila is None:
        return None
    return Materia(
        nombre=fila["nombre"],
        profesor=fila["profesor"],
        fecha_final=fila["fecha_final"],
        slug=fila["slug"] or ruta.parent.name,
        ruta=ruta_db.parent,
    )


def listar_materias(cfg: Config) -> list[Materia]:
    materias = []
    for ruta_db in sorted(cfg.subjects_dir.glob("*/materia.db")):
        m = cargar_materia(ruta_db.parent)
        if m:
            materias.append(m)
    return materias


def eliminar_materia(materia: Materia, con_documentos: bool) -> tuple[list[str], list[str]]:
    """Elimina el registro de uni y, opcionalmente, los documentos generados.

    Nunca borra archivos que uni no creó (p. ej. contenido previo en carpetas
    adoptadas ni `plantilla.docx`, que el usuario pudo personalizar).

    Devuelve (eliminados, conservados) como rutas relativas a la materia.
    """
    from . import database as database_mod

    eliminados: list[str] = []
    conservados: list[str] = []

    if con_documentos:
        conn = database_mod.conectar(materia.ruta_db)
        try:
            filas = conn.execute(
                "SELECT archivo FROM actividades WHERE archivo IS NOT NULL"
            ).fetchall()
        finally:
            conn.close()
        for fila in filas:
            documento = materia.ruta / fila["archivo"]
            if documento.exists():
                documento.unlink()
                eliminados.append(fila["archivo"])
        # limpiar directorios de unidad que hayan quedado vacíos
        for unidad_dir in sorted(materia.ruta.glob("u-*"), reverse=True):
            if unidad_dir.is_dir() and not any(unidad_dir.iterdir()):
                unidad_dir.rmdir()

    for sufijo in ("-wal", "-shm", "-journal", ""):
        lado = materia.ruta_db.with_name(materia.ruta_db.name + sufijo)
        if lado.exists():
            lado.unlink()

    # la carpeta se elimina solo si quedó totalmente vacía
    try:
        materia.ruta.rmdir()
        eliminados.append(".")
    except OSError:
        for restante in sorted(materia.ruta.rglob("*")):
            if restante.is_file():
                conservados.append(restante.relative_to(materia.ruta).as_posix())

    return eliminados, conservados
