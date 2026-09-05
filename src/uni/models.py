from dataclasses import dataclass
from datetime import date
from pathlib import Path


@dataclass
class Subject:
    nombre: str
    profesor: str
    fecha_final: str | None  # ISO
    slug: str
    ruta: Path


@dataclass
class ParsedActividad:
    """Resultado del parser de Blackboard (sin identidad en la base de datos)."""

    unidad: int | None
    numero: int | None
    tipo: str
    nombre_original: str | None
    fecha_entrega: date | None = None
    instrucciones: str | None = None

    @property
    def es_trabajo_final(self) -> bool:
        return self.unidad is None and self.numero is None


@dataclass
class Actividad:
    id: int
    unidad: int | None
    numero: int | None
    tipo: str
    nombre_original: str | None
    nombre_actual: str
    fecha_entrega: str | None  # ISO
    archivo: str | None  # ruta relativa a la materia
    instrucciones: str | None

    @property
    def titulo(self) -> str:
        if self.nombre_actual:
            return self.nombre_actual
        if self.numero is not None:
            return f"Actividad {self.numero}"
        return self.tipo or "Actividad"
