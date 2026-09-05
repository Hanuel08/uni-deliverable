"""Actividades: comparación contra SQLite y creación de documentos.

El flujo de importación es idempotente: correr dos veces el mismo
contenido de Blackboard no crea archivos ni filas duplicadas.
"""

from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from . import database as db
from .config import Config
from .documents import (
    DatosPortada,
    actualizar_titulo,
    generar_documento,
    mover_documento,
    ruta_libre,
)
from .models import Actividad, ParsedActividad
from .normalizer import formato_es, nombre_archivo_entregable
from .parser import parse


@dataclass
class Diferencia:
    campo: str
    valor_actual: str | None
    valor_nuevo: str | None

    def descripcion(self) -> str:
        return f"{self.campo}: {self.valor_actual!r} -> {self.valor_nuevo!r}"


@dataclass
class PlanImport:
    nuevas: list[ParsedActividad] = field(default_factory=list)
    sin_cambios: list[Actividad] = field(default_factory=list)
    con_diferencias: list[tuple[Actividad, list[Diferencia]]] = field(default_factory=list)

    @property
    def vacio(self) -> bool:
        return not self.nuevas and not self.con_diferencias


def _iso(fecha: date | None) -> str | None:
    return fecha.isoformat() if fecha else None


def _diferencias(actual: Actividad, nueva: ParsedActividad) -> list[Diferencia]:
    """Campos cuyo valor importado difiere del almacenado."""
    difs = []
    fecha_nueva = _iso(nueva.fecha_entrega)
    if fecha_nueva and actual.fecha_entrega != fecha_nueva:
        difs.append(Diferencia("fecha_entrega", actual.fecha_entrega, fecha_nueva))
    if nueva.instrucciones and (actual.instrucciones or "") != nueva.instrucciones.strip():
        difs.append(
            Diferencia("instrucciones", actual.instrucciones, nueva.instrucciones.strip())
        )
    if not actual.nombre_original and nueva.nombre_original:
        difs.append(
            Diferencia("nombre_original", None, nueva.nombre_original)
        )
    return difs


def preparar_import(texto: str, conn) -> PlanImport:
    """Compara el texto parseado contra la base de datos (sin efectos)."""
    plan = PlanImport()
    actividades = parse(texto)
    for p in actividades:
        existente = db.buscar_actividad(conn, p.unidad, p.numero, p.tipo)
        if existente is None:
            plan.nuevas.append(p)
            continue
        difs = _diferencias(existente, p)
        if difs:
            plan.con_diferencias.append((existente, difs))
        else:
            plan.sin_cambios.append(existente)
    return plan


def etiqueta(p: ParsedActividad) -> str:
    if p.es_trabajo_final:
        return "Trabajo Final"
    partes = [f"U-{p.unidad}", f"Actividad {p.numero}"]
    if p.tipo:
        partes.append(p.tipo)
    if p.nombre_original:
        partes.append(p.nombre_original)
    return " / ".join(partes)


def nombre_para_mostrar(p: ParsedActividad) -> str:
    if p.nombre_original:
        return p.nombre_original
    if p.numero is not None:
        return f"Actividad {p.numero}"
    return p.tipo or "Actividad"


def _ruta_relativa(p: ParsedActividad, nombre_estudiante: str = "") -> tuple[str, str]:
    """(subdirectorio relativo o '', nombre base sin extensión)."""
    if p.es_trabajo_final:
        titulo, sub, fallback = "Trabajo Final", "", "trabajo_final"
    else:
        titulo = nombre_para_mostrar(p)
        sub = f"u-{p.unidad}"
        fallback = f"actividad_{p.numero}"
    base = nombre_archivo_entregable(titulo, nombre_estudiante, fallback)
    return sub, base


def crear_actividades(
    plan_nuevas: list[ParsedActividad],
    materia,
    cfg: Config,
    conn,
    plantilla: Path | None = None,
) -> list[Actividad]:
    """Genera los .docx y registra las filas. Nunca sobrescribe archivos."""
    plantilla_efectiva = plantilla or (
        materia.ruta_plantilla if materia.ruta_plantilla.exists() else cfg.template
    )
    estudiante = cfg.estudiante
    autor = f"{estudiante.nombre} - ID {estudiante.id}".strip(" -")
    institucion = ", ".join(x for x in (estudiante.facultad, estudiante.universidad) if x)

    creadas: list[Actividad] = []
    for p in plan_nuevas:
        # Puede haber aparecido dentro de este mismo import (duplicado interno).
        if db.buscar_actividad(conn, p.unidad, p.numero, p.tipo) is not None:
            continue

        sub, base = _ruta_relativa(p, estudiante.nombre)
        destino_dir = materia.ruta / sub if sub else materia.ruta
        destino_abs = Path(ruta_libre(destino_dir / f"{base}.docx"))

        fecha_portada = p.fecha_entrega or date.today()
        datos = DatosPortada(
            titulo=nombre_para_mostrar(p),
            autor=autor,
            institucion=institucion or estudiante.universidad,
            materia=materia.nombre,
            profesor=materia.profesor,
            fecha=f"{estudiante.ciudad}, {formato_es(fecha_portada)}",
        )
        generar_documento(plantilla_efectiva, datos, p.instrucciones, destino_abs)

        relativo = destino_abs.relative_to(materia.ruta).as_posix()
        id_nueva = db.insertar_actividad(
            conn,
            unidad=p.unidad,
            numero=p.numero,
            tipo=p.tipo,
            nombre_original=p.nombre_original,
            nombre_actual=nombre_para_mostrar(p),
            fecha_entrega=_iso(p.fecha_entrega),
            archivo=relativo,
            instrucciones=p.instrucciones,
        )
        creada = db.obtener_actividad(conn, id_nueva)
        assert creada is not None
        creadas.append(creada)
    return creadas


def aplicar_actualizaciones(
    pares: list[tuple[Actividad, list[Diferencia]]], conn
) -> int:
    for actividad, diferencias in pares:
        campos = {d.campo: d.valor_nuevo for d in diferencias}
        db.actualizar_actividad(conn, actividad.id, campos)
    return len(pares)


def renombrar_actividad(
    actividad: Actividad, nuevo_nombre: str, materia, nombre_estudiante: str = ""
) -> Actividad:
    """Renombra en DB + archivo + título interno. Conserva identidad y original."""
    nuevo_nombre = " ".join(nuevo_nombre.split())
    if not nuevo_nombre:
        raise ValueError("El nuevo nombre está vacío.")

    conn = db.conectar(materia.ruta_db)
    try:
        vieja_ruta = materia.ruta / actividad.archivo if actividad.archivo else None
        base_nuevo = nombre_archivo_entregable(
            nuevo_nombre,
            nombre_estudiante,
            fallback=f"actividad_{actividad.numero}",
        )
        nueva_ruta = None
        if vieja_ruta and vieja_ruta.exists():
            # Ruta relativa: se ancla al directorio del archivo original.
            nueva_ruta = mover_documento(vieja_ruta, f"{base_nuevo}.docx")

        cambios = {"nombre_actual": nuevo_nombre}
        if nueva_ruta is not None:
            cambios["archivo"] = nueva_ruta.relative_to(materia.ruta).as_posix()
        db.actualizar_actividad(conn, actividad.id, cambios)

        if vieja_ruta and nueva_ruta:
            actualizar_titulo(nueva_ruta, actividad.nombre_actual, nuevo_nombre)

        actualizada = db.obtener_actividad(conn, actividad.id)
        assert actualizada is not None
        return actualizada
    finally:
        conn.close()
