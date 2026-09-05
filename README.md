# uni

Gestor local de materias y entregables universitarios para UNICARIBE.

`uni` organiza tus asignaciones de Blackboard sin conexión a internet:

1. Creas una materia.
2. Pegas el contenido copiado de Blackboard.
3. La app detecta las actividades entregables, compara contra su base de datos
   y genera un `.docx` por actividad usando tu plantilla APA7.

Sin nube, sin APIs, sin IA: parsing determinista con expresiones regulares y
SQLite como fuente de verdad.

---

## Instalación

```bash
cd ~/main/workspace/projects/uni-deliverable
python -m venv .venv          # si no existe
.venv/bin/pip install -e .
```

El comando queda disponible como `.venv/bin/uni` (o `uni` si activas el venv).

## Configuración

Vive en `~/.config/uni/config.toml`. Se crea automáticamente en el primer uso:

```toml
subjects_dir = "~/main/college/subjects"
template = "~/.local/share/uni/templates/default.docx"

[estudiante]
nombre = "Hanuel José Martínez Guzmán"
id = "A00178938"
universidad = "Universidad del Caribe"
facultad = "Facultad de Tecnología"
ciudad = "Santo Domingo"
```

- Las rutas admiten `~`.
- Si la plantilla no existe, se busca automáticamente una candidata conocida
  (tu `trabajo_academico_plantilla_APA7.docx`) o se genera una básica.
- Para usar otra configuración (tests, pruebas): exporta `UNI_CONFIG=/ruta/a/config.toml`.

---

## Uso

### Menú interactivo

```bash
uni
```

```
UNICARIBE Task Manager
  1. Nueva materia
  2. Agregar actividades
  3. Ver materias
  4. Ver actividades
  5. Editar actividad
  6. Eliminar materia
  7. Salir
```

### Crear una materia

```bash
uni new
```

```
Nombre de la materia:
> matemática básica i
Profesor:
> juan pérez
Fecha de finalización (ej.: 31/8/26):
> 31/8/26
```

Los datos se normalizan (`Matemática Básica I`, `Juan Pérez`, `2026-08-31`) y se
crea `~/main/college/subjects/matematica_basica_i/` con su `materia.db`,
`plantilla.docx` y carpetas `u-N/` según hagan falta.

Fechas aceptadas: `31/8/26`, `31/08/2026`, `31-08-2026`, `2026-08-31`,
`31 de agosto de 2026`.

### Importar actividades desde Blackboard

Copia todo el contenido de la página del curso en Blackboard y luego:

```bash
uni add                    # pega el texto y finaliza con Ctrl+D
uni add --file input-example.txt
cat texto.txt | uni add --materia matematica_basica_i
```

La app detecta encabezados como:

```
Unidad 4. Actividad 3. Entregable. Esquematizar
Fecha de entrega: 31/8/26 23:58 (UTC-4)
```

y **ignora** los recursos (`Unidad N. Recurso N.`), contadores
("1 de 6 completados"), botones ("Marcar como completado") y demás ruido.

Casos que maneja:

| Encabezado en Blackboard                          | Resultado |
|---|---|
| `Actividad 3. Entregable. Esquematizar`            | tipo + nombre |
| `Actividad 2. Entregable`                          | sin nombre → archivo `actividad_2.docx` |
| `Actividad 3. Introducción a La Lógica. Autocorregible` | nombre primero, tipo al final |
| `Actividad 2. Entregar. Resolución de Problemas`   | typo `Entregar` → `Entregable` |
| `Trabajo Final` (sin unidad)                       | archivo en la raíz de la materia |

Después muestra el plan y pide confirmación antes de crear cualquier cosa:

```
Actividades nuevas (15):
  + U-4 / Actividad 3 / Entregable / Esquematizar — entrega 31 de agosto de 2026
  ...
Ya existentes sin cambios: 0

¿Crear las actividades nuevas? [S/n]
```

**Es idempotente**: importar el mismo contenido dos veces no crea duplicados;
la segunda pasada reporta todo como ya existente. Si una fecha cambió en
Blackboard, ofrece actualizar el metadato.

### Ver materias y actividades

```bash
uni list              # todas las materias
uni list matematica   # actividades de una materia (acepta prefijo del slug)
```

### Editar / renombrar

```bash
uni edit [slug]
```

Selecciona la actividad y puedes renombrarla o cambiarle la fecha. Al renombrar
se actualizan **las tres cosas a la vez**:

1. `nombre_actual` en SQLite,
2. el archivo (`esquematizar.docx` → `esquema_de_los_tipos_de_conjuntos.docx`),
3. el título dentro del documento.

El nombre original de Blackboard y la identidad de la actividad nunca se pierden.

### Eliminar una materia

```bash
uni delete [slug]        # o la opción 6 del menú
```

Ofrece dos niveles, para que uni jamás destruya algo que no creó:

1. **Quitar solo el registro** — borra `materia.db`; todos los `.docx` y
   cualquier otro archivo se conservan intactos.
2. **Eliminar también los documentos generados** — además borra los `.docx`
   registrados en la base de datos (con vista previa y confirmación escribiendo
   `ELIMINAR`). Los archivos ajenos (apuntes tuyos, PDFs previos) y
   `plantilla.docx` nunca se tocan; los directorios `u-N` se quitan solo si
   quedan vacíos.

---

## Estructura creada

```
matematica_basica_i/
├── materia.db          # fuente de verdad (identidad = unidad + número + tipo)
├── plantilla.docx      # copia de tu plantilla APA7
├── trabajo_final.docx
├── u-1/
│   ├── construye_la_tabla_de_verdad.docx
│   └── actividad_2.docx
├── u-4/
│   └── esquematizar.docx
└── u-5/
```

- Solo se crean directorios `u-N` cuando la unidad tiene actividades.
- **Nunca se sobrescribe un documento existente**: ante colisión se crea `-2`.

## Documento generado

Cada entregable sale de tu plantilla (estilos, márgenes y formato intactos):

```
[Portada]
Esquematizar
Hanuel José Martínez Guzmán - ID A00178938
Facultad de Tecnología, Universidad del Caribe
Matemática Básica I
Juan Pérez
Santo Domingo, 31 de agosto de 2026

[salto de página]
Mandato / instrucciones de la actividad
...instrucciones detectadas (si las hay; si no, se deja vacío)...
```

---

## Desarrollo

```bash
.venv/bin/pip install -e ".[dev]"
.venv/bin/pytest
```

Los tests usan como fixture real el contenido de `input-example.txt`
(copiado en `tests/fixtures/`). No requieren red ni archivos externos.

Estructura del código:

| Módulo | Responsabilidad |
|---|---|
| `parser.py` | Extraer actividades del texto de Blackboard (puro, sin IO) |
| `normalizer.py` | Títulos, slugs y fechas |
| `database.py` | Esquema y consultas SQLite |
| `config.py` | Carga/bootstrap de configuración |
| `subjects.py` | Creación y carga de materias |
| `activities.py` | Import idempotente, diferencias y renombrado |
| `documents.py` | Generación y manipulación de `.docx` |
| `cli.py` | Subcomandos y menú interactivo |
