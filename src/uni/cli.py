"""Interfaz de línea de comandos: subcomandos + menú interactivo."""

import argparse
import sys
from datetime import date
from pathlib import Path

from . import activities as act
from . import database as db
from .config import Config, bootstrap
from .models import Actividad
from .normalizer import formato_es, parse_fecha
from .subjects import Materia, cargar_materia, crear_materia, listar_materias


# --- utilidades de entrada/salida ---------------------------------------

def _preguntar(mensaje: str) -> str:
    try:
        valor = input(f"{mensaje}\n> ").strip()
    except EOFError:
        raise SystemExit(130)
    return valor


def _confirmar(mensaje: str, defecto: bool = True) -> bool:
    sufijo = "[S/n]" if defecto else "[s/N]"
    while True:
        respuesta = _preguntar(f"{mensaje} {sufijo}").lower()
        if not respuesta:
            return defecto
        if respuesta in ("s", "si", "sí"):
            return True
        if respuesta in ("n", "no"):
            return False


def _elegir(opciones: list[str], mensaje: str) -> int | None:
    """Muestra una lista numerada; devuelve el índice elegido o None."""
    if not opciones:
        return None
    for i, texto in enumerate(opciones, 1):
        print(f"  {i}. {texto}")
    while True:
        bruto = _preguntar(mensaje)
        if bruto.isdigit():
            indice = int(bruto)
            if 1 <= indice <= len(opciones):
                return indice - 1
        print("Opción inválida.")


def _fecha_legible(iso: str | None) -> str:
    if not iso:
        return "sin fecha"
    fecha = parse_fecha(iso)
    return formato_es(fecha) if fecha else iso


def _etiqueta_actividad(a: Actividad) -> str:
    if a.unidad is None and a.numero is None:
        return f"Trabajo Final ({a.tipo})"
    unidad = f"U-{a.unidad}" if a.unidad is not None else "U-?"
    numero = f"Actividad {a.numero}" if a.numero is not None else ""
    tipo = f" / {a.tipo}" if a.tipo else ""
    nombre = f" — {a.nombre_actual}"
    return f"{unidad} / {numero}{tipo}{nombre}".replace(" /  ", " / ").strip()


def _seleccionar_materia(cfg: Config, slug: str | None) -> Materia | None:
    materias = listar_materias(cfg)
    if not materias:
        print("Aún no hay materias. Crea una con 'uni new'.")
        return None
    if slug:
        for m in materias:
            if m.slug == slug or m.slug.startswith(slug):
                return m
        print(f"No encontré ninguna materia con slug '{slug}'.")
        return None
    if len(materias) == 1:
        print(f"(Única materia: {materias[0].nombre})")
        return materias[0]
    indice = _elegir([m.nombre for m in materias], "Selecciona una materia:")
    return materias[indice] if indice is not None else None


# --- comandos -------------------------------------------------------------

def cmd_new(cfg: Config) -> None:
    print("Nueva materia\n" + "-" * 30)
    nombre = _preguntar("Nombre de la materia:")
    if not nombre:
        print("El nombre es obligatorio.")
        return
    profesor = _preguntar("Profesor:")
    fecha_final = _preguntar("Fecha de finalización (ej.: 31/8/26):")

    try:
        materia = crear_materia(cfg, nombre, profesor, fecha_final or None)
    except ValueError as e:
        print(f"Error: {e}")
        return
    except FileExistsError as e:
        print(f"Error: {e}")
        return

    print("\nDatos normalizados:")
    print(f"Materia:  {materia.nombre}")
    print(f"Profesor: {materia.profesor}")
    print(f"Finaliza: {_fecha_legible(materia.fecha_final)}")
    print(f"Carpeta:  {materia.ruta}")
    if materia.adoptada:
        print(
            "\nNota: la carpeta ya existía; se registró como materia de uni "
            "sin modificar su contenido (solo se agregaron materia.db y "
            "plantilla.docx)."
        )
    print("\nUsa 'uni add' para importar actividades.")


def _leer_contenido(ruta_archivo: str | None) -> str | None:
    if ruta_archivo:
        ruta = Path(ruta_archivo).expanduser()
        if not ruta.exists():
            print(f"No existe el archivo: {ruta}")
            return None
        return ruta.read_text(encoding="utf-8")
    if not sys.stdin.isatty():
        return sys.stdin.read()
    print(
        "\nPega el contenido copiado desde Blackboard y finaliza con "
        "Ctrl+D (Linux) o Ctrl+Z + Enter (Windows):"
    )
    return sys.stdin.read()


def cmd_add(cfg: Config, ruta_archivo: str | None, slug: str | None) -> None:
    contenido = _leer_contenido(ruta_archivo)
    if contenido is None:
        return
    if not contenido.strip():
        print("No recibí ningún contenido.")
        return

    materia = _seleccionar_materia(cfg, slug)
    if materia is None:
        print("No hay materia seleccionada. Crea una con 'uni new'.")
        return

    conn = db.conectar(materia.ruta_db)
    try:
        plan = act.preparar_import(contenido, conn)

        print(f"\nMateria: {materia.nombre}")

        if plan.vacio:
            total_conocidas = len(plan.sin_cambios) + len(plan.con_diferencias)
            print(
                f"No se detectó nada nuevo que hacer "
                f"({total_conocidas} actividad(es) ya existentes)."
            )
            return

        if plan.nuevas:
            print(f"\nActividades nuevas ({len(plan.nuevas)}):")
            for p in plan.nuevas:
                fecha = f" — entrega {_fecha_legible(act._iso(p.fecha_entrega))}" \
                    if p.fecha_entrega else ""
                print(f"  + {act.etiqueta(p)}{fecha}")

        if plan.sin_cambios:
            print(f"\nYa existentes sin cambios: {len(plan.sin_cambios)}")

        if plan.con_diferencias:
            print(f"\nCon información distinta ({len(plan.con_diferencias)}):")
            for actividad, diferencias in plan.con_diferencias:
                print(f"  ~ {_etiqueta_actividad(actividad)}")
                for d in diferencias:
                    print(f"      {d.descripcion()}")

        creadas: list[Actividad] = []
        if plan.nuevas:
            if _confirmar("\n¿Crear las actividades nuevas?"):
                plantilla = (
                    materia.ruta_plantilla if materia.ruta_plantilla.exists()
                    else cfg.template
                )
                creadas = act.crear_actividades(plan.nuevas, materia, cfg, conn, plantilla)
                for a in creadas:
                    print(f"  creado: {a.archivo}")

        actualizadas = 0
        if plan.con_diferencias and _confirmar("\n¿Actualizar los metadatos cambiados?"):
            actualizadas = act.aplicar_actualizaciones(plan.con_diferencias, conn)
            print(f"  {actualizadas} actividad(es) actualizada(s).")

        print(
            f"\nResumen: {len(creadas)} nuevas, "
            f"{len(plan.sin_cambios)} existentes, {actualizadas} actualizadas."
        )
    finally:
        conn.close()


def cmd_list(cfg: Config, slug: str | None) -> None:
    if slug is None:
        materias = listar_materias(cfg)
        if not materias:
            print("Aún no hay materias. Crea una con 'uni new'.")
            return
        print(f"\n{'Materia':38} {'Profesor':28} {'Finaliza':12} Actividades")
        print("-" * 95)
        for m in materias:
            conn = db.conectar(m.ruta_db)
            try:
                total = len(db.listar_actividades(conn))
            finally:
                conn.close()
            print(f"{m.nombre:38} {m.profesor:28} {(m.fecha_final or '—'):12} {total}")
        return

    materia = _seleccionar_materia(cfg, slug)
    if materia is None:
        return
    conn = db.conectar(materia.ruta_db)
    try:
        lista = db.listar_actividades(conn)
    finally:
        conn.close()
    if not lista:
        print(f"'{materia.nombre}' todavía no tiene actividades.")
        return
    print(f"\n{materia.nombre} — Prof. {materia.profesor}")
    unidad_anterior: object = object()
    for a in lista:
        if a.unidad != unidad_anterior:
            encabezado = "Trabajo Final" if a.unidad is None else f"Unidad {a.unidad}"
            print(f"\n{encabezado}")
            unidad_anterior = a.unidad
        estado = "ok" if (a.archivo and (materia.ruta / a.archivo).exists()) else "sin archivo"
        print(f"  {_etiqueta_actividad(a)}  [{_fecha_legible(a.fecha_entrega)}] ({estado})")


def cmd_edit(cfg: Config, slug: str | None) -> None:
    materia = _seleccionar_materia(cfg, slug)
    if materia is None:
        return

    conn = db.conectar(materia.ruta_db)
    try:
        lista = db.listar_actividades(conn)
    finally:
        conn.close()
    if not lista:
        print(f"'{materia.nombre}' no tiene actividades que editar.")
        return

    indice = _elegir(
        [_etiqueta_actividad(a) for a in lista], "Selecciona una actividad:"
    )
    if indice is None:
        return
    actividad = lista[indice]

    while True:
        print(f"\nNombre actual: {actividad.nombre_actual}")
        print(f"Nombre original (Blackboard): {actividad.nombre_original or '(ninguno)'}")
        print(f"Fecha de entrega: {_fecha_legible(actividad.fecha_entrega)}")
        print("\n¿Qué quieres hacer?")
        opcion = _elegir(
            ["Renombrar", "Cambiar fecha de entrega", "Salir"],
            "Selecciona una opción:",
        )
        if opcion is None or opcion == 2:
            return
        if opcion == 0:
            nuevo = _preguntar("Nuevo nombre:")
            if not nuevo or nuevo == actividad.nombre_actual:
                continue
            viejo_archivo = actividad.archivo
            actividad = act.renombrar_actividad(
                actividad, nuevo, materia, cfg.estudiante.nombre
            )
            print(f"Renombrada a: {actividad.nombre_actual}")
            if actividad.archivo != viejo_archivo:
                print(f"Archivo: {viejo_archivo} -> {actividad.archivo}")
        elif opcion == 1:
            bruto = _preguntar("Nueva fecha (ej.: 15/9/26):")
            fecha = parse_fecha(bruto)
            if fecha is None:
                print("No entendí la fecha.")
                continue
            conn = db.conectar(materia.ruta_db)
            try:
                db.actualizar_actividad(conn, actividad.id, {"fecha_entrega": fecha.isoformat()})
                actualizada = db.obtener_actividad(conn, actividad.id)
            finally:
                conn.close()
            if actualizada is not None:
                actividad = actualizada
            print(f"Fecha actualizada a {formato_es(fecha)}.")


def cmd_delete(cfg: Config, slug: str | None) -> None:
    materia = _seleccionar_materia(cfg, slug)
    if materia is None:
        return

    conn = db.conectar(materia.ruta_db)
    try:
        actividades = db.listar_actividades(conn)
    finally:
        conn.close()

    print(f"\nMateria: {materia.nombre}")
    print(f"Carpeta: {materia.ruta}")
    print(f"Actividades registradas: {len(actividades)}")

    opcion = _elegir(
        [
            "Quitar solo el registro de uni (conserva todos los archivos)",
            "Eliminar también los documentos .docx generados por uni",
            "Cancelar",
        ],
        "¿Qué quieres eliminar?",
    )
    if opcion is None or opcion == 2:
        return

    con_documentos = opcion == 1
    if con_documentos:
        documentos = [
            a.archivo for a in actividades if a.archivo
            and (materia.ruta / a.archivo).exists()
        ]
        if documentos:
            print("\nSe van a eliminar estos documentos:")
            for documento in documentos:
                print(f"  - {documento}")
        else:
            print("\nNo hay documentos generados que eliminar.")
        confirmacion = _preguntar('Escribe "ELIMINAR" para confirmar:')
        if confirmacion.strip().upper() != "ELIMINAR":
            print("Cancelado. No se borró nada.")
            return

    from .subjects import eliminar_materia

    eliminados, conservados = eliminar_materia(materia, con_documentos)

    if materia.ruta.exists():
        print(f"\nRegistro eliminado. La carpeta se conserva ({materia.ruta}).")
    else:
        print("\nMateria eliminada por completo.")
    if conservados:
        print("Archivos que NO se tocaron:")
        for archivo in conservados:
            print(f"  = {archivo}")


# --- menú interactivo ------------------------------------------------------

def _menu(cfg: Config) -> None:
    while True:
        print("\nUNICARIBE Task Manager\n" + "=" * 40)
        opciones = [
            "Nueva materia",
            "Agregar actividades",
            "Ver materias",
            "Ver actividades",
            "Editar actividad",
            "Eliminar materia",
            "Salir",
        ]
        indice = _elegir(opciones, "Selecciona una opción:")
        if indice is None or indice == 6:
            break
        try:
            if indice == 0:
                cmd_new(cfg)
            elif indice == 1:
                cmd_add(cfg, None, None)
            elif indice == 2:
                cmd_list(cfg, None)
            elif indice == 3:
                materia = _seleccionar_materia(cfg, None)
                if materia:
                    cmd_list(cfg, materia.slug)
            elif indice == 4:
                cmd_edit(cfg, None)
            elif indice == 5:
                cmd_delete(cfg, None)
        except KeyboardInterrupt:
            print()


def construir_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="uni",
        description="Gestor local de materias y entregables universitarios.",
    )
    sub = parser.add_subparsers(dest="comando")

    p_new = sub.add_parser("new", help="Crear una nueva materia (interactivo).")
    p_add = sub.add_parser(
        "add", help="Importar actividades desde texto copiado de Blackboard."
    )
    p_add.add_argument(
        "--file", metavar="ARCHIVO", help="Leer el contenido desde un archivo."
    )
    p_add.add_argument(
        "--materia", metavar="SLUG", help="Slug (o prefijo) de la materia destino."
    )
    p_list = sub.add_parser("list", help="Ver materias o las actividades de una.")
    p_list.add_argument("materia", nargs="?", help="Slug de la materia (opcional).")
    p_edit = sub.add_parser("edit", help="Editar o renombrar una actividad.")
    p_edit.add_argument("materia", nargs="?", help="Slug de la materia (opcional).")
    p_del = sub.add_parser("delete", help="Eliminar una materia registrada.")
    p_del.add_argument("materia", nargs="?", help="Slug de la materia (opcional).")
    return parser


def main(argv: list[str] | None = None) -> None:
    args = construir_parser().parse_args(argv)
    try:
        cfg = bootstrap()
    except Exception as e:  # configuración ilegible
        print(f"Error cargando la configuración: {e}")
        raise SystemExit(1)

    try:
        if args.comando == "new":
            cmd_new(cfg)
        elif args.comando == "add":
            cmd_add(cfg, args.file, args.materia)
        elif args.comando == "list":
            cmd_list(cfg, args.materia)
        elif args.comando == "edit":
            cmd_edit(cfg, args.materia)
        elif args.comando == "delete":
            cmd_delete(cfg, args.materia)
        else:
            _menu(cfg)
    except KeyboardInterrupt:
        print("\nCancelado.")
        raise SystemExit(130)
    except BrokenPipeError:
        raise SystemExit(0)


if __name__ == "__main__":
    main()
