"""Carga y creación de configuración (~/.config/uni/config.toml).

Las rutas se expanden siempre (`~`); nunca se asume un home fijo.
"""

import os
import shutil
import tomllib
from dataclasses import dataclass
from pathlib import Path

CONFIG_DIR = Path("~/.config/uni")
DATA_DIR = Path("~/.local/share/uni")

# Fuentes donde buscar una plantilla inicial si el usuario no tiene ninguna.
_PLANTILLAS_CANDIDATAS = [
    "~/main/college/files/trabajo_academico_plantilla_APA7.docx",
]

_DEFAULT_TOML = """\
# Configuración de uni. Las rutas admiten '~'.
subjects_dir = "~/main/college/subjects"
template = "~/.local/share/uni/templates/default.docx"

[estudiante]
nombre = "Hanuel José Martínez Guzmán"
id = "A00178938"
universidad = "Universidad del Caribe"
facultad = "Facultad de Tecnología"
ciudad = "Santo Domingo"
"""


@dataclass
class Estudiante:
    nombre: str
    id: str
    universidad: str
    facultad: str
    ciudad: str


@dataclass
class Config:
    subjects_dir: Path
    template: Path
    estudiante: Estudiante


def _expandir(ruta: str) -> Path:
    return Path(os.path.expanduser(ruta))


def ruta_config(override: str | None = None) -> Path:
    """Ruta del archivo de configuración (env UNI_CONFIG > default)."""
    elegida = override or os.environ.get("UNI_CONFIG") or str(CONFIG_DIR / "config.toml")
    return _expandir(elegida)


def cargar(ruta: Path | None = None) -> Config:
    ruta = ruta or ruta_config()
    datos: dict = {}
    if ruta.exists():
        with open(ruta, "rb") as f:
            datos = tomllib.load(f)

    subjects_dir = _expandir(
        datos.get("subjects_dir", "~/main/college/subjects")
    )
    template = _expandir(datos.get("template", str(DATA_DIR / "templates/default.docx")))
    est = datos.get("estudiante", {})
    estudiante = Estudiante(
        nombre=est.get("nombre", "Estudiante"),
        id=str(est.get("id", "")),
        universidad=est.get("universidad", "Universidad del Caribe"),
        facultad=est.get("facultad", ""),
        ciudad=est.get("ciudad", "Santo Domingo"),
    )
    return Config(subjects_dir=subjects_dir, template=template, estudiante=estudiante)


def asegurar_directorios(cfg: Config) -> None:
    cfg.subjects_dir.mkdir(parents=True, exist_ok=True)


def bootstrap(ruta: Path | None = None, plantilla_fuente: Path | None = None) -> Config:
    """Crea config.toml y la plantilla por defecto si no existen.

    Orden para obtener la plantilla inicial:
    1. La que ya exista en la ruta configurada.
    2. Copiar una candidata conocida del sistema del usuario.
    3. Generar una básica con python-docx.
    """
    from .documents import crear_plantilla_basica  # import tardío: evita ciclos

    ruta = ruta or ruta_config()
    cfg = cargar(ruta)

    if not ruta.exists():
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_text(_DEFAULT_TOML, encoding="utf-8")

    if not cfg.template.exists():
        fuentes = [plantilla_fuente] if plantilla_fuente else []
        fuentes += [_expandir(p) for p in _PLANTILLAS_CANDIDATAS]
        for fuente in fuentes:
            if fuente.exists():
                cfg.template.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(fuente, cfg.template)
                break
        else:
            cfg.template.parent.mkdir(parents=True, exist_ok=True)
            crear_plantilla_basica(cfg.template)

    asegurar_directorios(cfg)
    return cargar(ruta)


def listar_materias(cfg: Config) -> list[Path]:
    """Devuelve las rutas materia.db de las materias existentes."""
    if not cfg.subjects_dir.exists():
        return []
    return sorted(cfg.subjects_dir.glob("*/materia.db"))
