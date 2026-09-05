# AGENTS.md

## Project Overview

`uni` is a local CLI tool for managing university subjects and assignments.

The tool is designed around a simple workflow:

1. Create a subject.
2. Copy course content directly from Blackboard.
3. Parse the copied text and detect assignments.
4. Create and maintain `.docx` files for those assignments.
5. Allow assignments and subject metadata to be edited later.

The project is intentionally local-first. It should not depend on Blackboard APIs, cloud services, AI APIs, or an internet connection for its core functionality.

The primary environment is Linux.

---

## Core Principles

### 1. Prefer deterministic behavior

Blackboard parsing must be implemented using deterministic rules and regular expressions.

Do **not** use an LLM or external AI service to interpret Blackboard content.

The same input should produce the same result every time.

### 2. SQLite is the source of truth

The filename of an assignment is not its identity.

Assignment identity and metadata must be stored in SQLite.

Renaming:

```text
esquematizar.docx
```

to:

```text
esquema_de_los_tipos_de_conjuntos.docx
```

must not lose the original Blackboard activity identity.

### 3. Never destroy user work

Existing `.docx` files must never be overwritten automatically.

When importing Blackboard content:

* Existing identical activities should be detected.
* Existing documents must remain untouched unless the user explicitly chooses to update them.
* New activities should receive new files.
* Accidental duplicates should be detected whenever possible.

### 4. Keep the first version simple

Do not introduce unnecessary abstractions, frameworks, databases, services, or dependencies.

Python's standard library should be preferred whenever it is sufficient.

Important standard-library tools include:

* `argparse`
* `sqlite3`
* `pathlib`
* `re`
* `datetime`
* `json`
* `tomllib` / TOML-related functionality where appropriate

The main external dependency is expected to be:

```text
python-docx
```

---

# User Workflow

## Create a subject

Command:

```bash
uni new
```

Interactive flow:

```text
Nueva materia

Nombre de la materia:
> matemática básica i

Profesor:
> juan pérez

Fecha de finalización:
> 31/8/26
```

Normalize the resulting data:

```text
Materia: Matemática Básica I
Profesor: Juan Pérez
Finaliza: 31/08/2026
```

Create:

```text
~/main/college/subjects/matematica_basica_i/
```

with the subject database and template.

Do **not** create `u-*` directories until activities belonging to those units actually exist.

---

# Blackboard Import

Command:

```bash
uni add
```

The command must allow the user to paste Blackboard text into an editor or another appropriate input mechanism.

The parser should identify activity headers such as:

```text
Unidad 1. Actividad 1. Entregable. Construye La Tabla De Verdad
```

and:

```text
Unidad 4. Actividad 3. Entregable. Esquematizar
```

Extract at minimum:

* unit number
* activity number
* activity type
* original name
* assignment content when reliably available
* due date when available

Example:

```text
Unidad 4. Actividad 3. Entregable. Esquematizar
```

becomes conceptually:

```text
unidad = 4
numero = 3
tipo = Entregable
nombre_original = Esquematizar
```

---

# Resources vs Activities

Blackboard contains resources that are not assignments.

For example:

```text
Unidad 4. Recurso 1. Número Complejo
```

must **not** become an assignment document.

The parser should initially focus on:

```text
Unidad N. Actividad N. ...
```

and ignore:

```text
Unidad N. Recurso N. ...
```

Do not create files for resources unless this behavior is explicitly added later.

---

# Parsing Strategy

The parser should be designed around Blackboard's predictable structure.

Do not attempt to understand arbitrary natural language.

Use a staged parsing process:

1. Detect activity headers.
2. Split the input into activity blocks.
3. Extract metadata from each block.
4. Extract dates and assignment instructions when possible.
5. Normalize the extracted data.
6. Compare against SQLite.
7. Report existing and new activities.
8. Create only the required files.

The parser must tolerate irrelevant Blackboard text between activities.

For example:

```text
Marcar como completado
...
Fecha de entrega: 22/8/26 23:58 (UTC-4)
...
```

should not break activity detection.

---

# Activity Identity

The database must preserve the Blackboard identity of an activity.

At minimum, an activity record should contain:

```text
id
unidad
numero
tipo
nombre_original
nombre_actual
fecha_entrega
archivo
```

The exact schema may evolve, but the following concepts must remain available:

* unit
* activity number
* activity type
* original name
* current/display name
* due date
* generated document path

An activity should be considered the same activity when its Blackboard identity and relevant metadata indicate that it is the same assignment.

Do not use the filename as the primary identifier.

---

# Duplicate Handling

If the user imports:

```text
Unidad 4. Actividad 3. Entregable. Esquematizar
```

and the activity already exists, do not silently create another file.

Report something similar to:

```text
Actividad ya existente:
U-4 / Actividad 3 / Esquematizar
```

If the imported information differs, ask whether the existing metadata should be updated.

If two genuinely different activities have the same name, filenames may be differentiated:

```text
esquematizar.docx
esquematizar-2.docx
```

The database must still distinguish the activities.

---

# Idempotency

`uni add` should be as idempotent as practical.

Running:

```bash
uni add
```

twice with the same Blackboard content should not create duplicate documents.

Example:

```text
7 actividades ya existentes
5 actividades nuevas
```

Only the five new activities should be proposed for creation.

The user must be able to import Blackboard content repeatedly throughout the semester.

---

# Subject Structure

A subject should look approximately like:

```text
matematica_basica_i/
├── materia.db
├── plantilla.docx
├── u-1/
│   ├── construye_la_tabla_de_verdad.docx
│   └── actividad_2.docx
├── u-2/
│   ├── expresion_de_conjuntos.docx
│   └── esquematizar.docx
├── u-3/
├── u-4/
└── u-5/
```

Only create a unit directory when at least one activity from that unit exists.

---

# Subject Metadata

Each subject should store at least:

```text
nombre
profesor
fecha_final
slug
```

Example:

```text
nombre:
Matemática Básica I

profesor:
Juan Pérez

fecha_final:
2026-08-31

slug:
matematica_basica_i
```

The slug is for filesystem paths only.

Display names should preserve proper capitalization and accents.

---

# Normalization

Normalization should be centralized in reusable functions.

## Subject and person names

These inputs:

```text
MATEMÁTICA BÁSICA I
matemática básica i
MaTeMáTiCa BáSiCa I
```

should normalize to:

```text
Matemática Básica I
```

Likewise:

```text
juan pérez
JUAN PÉREZ
Juan Pérez
```

should normalize to:

```text
Juan Pérez
```

Do not remove accents from display names.

## Slugs

Filesystem slugs should be lowercase, ASCII-friendly, and predictable.

Example:

```text
Matemática Básica I
```

becomes:

```text
matematica_basica_i
```

## Filenames

Assignment filenames should follow the same slugification rules:

```text
Esquematizar
```

becomes:

```text
esquematizar.docx
```

---

# Date Handling

The application should accept common date formats.

Examples:

```text
31/8/26
31/08/2026
31-08-2026
31 de agosto de 2026
```

Internally normalize dates to ISO format:

```text
2026-08-31
```

When displaying dates to the user or inserting them into documents, use a human-readable Spanish format:

```text
31 de agosto de 2026
```

Blackboard timestamps may contain timezone information such as:

```text
23:58 (UTC-4)
```

Do not silently convert dates across timezones unless there is a clear reason to do so.

---

# DOCX Generation

Use `python-docx`.

Documents should be generated from the configured template rather than building every document from scratch whenever possible.

The template should preserve:

* styles
* headers
* footers
* margins
* page configuration
* existing formatting

A generated assignment should contain approximately:

```text
Portada

Esquematizar

Hanuel José Martínez Guzmán - ID A00178938
Facultad de Tecnología, Universidad del Caribe
Matemática Básica I
Juan Pérez
Santo Domingo, 31 de agosto de 2026

[Page break]

Mandato / instrucciones de la actividad

[Space for the student's work]
```

The exact visual formatting belongs to the template and should not be hardcoded unnecessarily.

---

# Activity Instructions

Do not assume that arbitrary text following an activity header belongs to that activity.

For example:

```text
Unidad 2. Actividad 1. Entregable. Expresión de Conjuntos

Fecha de entrega: 22/8/26 23:58

Unidad 2. Actividad 2. Entregable. Esquematizar
```

clearly separates two activities.

The parser must use subsequent activity headers as boundaries.

If assignment instructions can be extracted reliably, include them in the generated document.

If they cannot be extracted reliably, do not invent or guess them.

It is better to leave the instructions empty than to put incorrect content into a student's assignment.

---

# Editing

Command:

```bash
uni edit
```

should allow editing existing subject/activity metadata.

Example:

```text
Selecciona una materia:

1. Matemática Básica I
2. Desarrollo Sostenible

> 1
```

Then:

```text
Selecciona una actividad:

1. Construye La Tabla De Verdad
2. Expresión De Conjuntos
3. Esquematizar

> 3
```

Rename:

```text
Nombre actual:
Esquematizar

Nuevo nombre:
> Esquema de los tipos de conjuntos
```

The following must happen:

1. Update `nombre_actual` in SQLite.
2. Rename the `.docx` file.
3. Update the title inside the document when applicable.
4. Preserve the original Blackboard name.
5. Preserve the activity identity.

---

# CLI

The application should support both an interactive menu and direct subcommands.

Interactive:

```bash
uni
```

Example:

```text
UNICARIBE Task Manager

1. Nueva materia
2. Agregar actividades
3. Ver materias
4. Ver actividades
5. Editar actividad
6. Salir
```

Direct commands:

```bash
uni new
uni add
uni list
uni edit
```

Use `argparse` for command parsing.

Commands should provide useful `--help` output.

---

# Configuration

User configuration should live in:

```text
~/.config/uni/config.toml
```

Example:

```toml
subjects_dir = "~/main/college/subjects"
default_template = "~/.local/share/uni/templates/default.docx"
```

Application data/templates may live in:

```text
~/.local/share/uni/
├── config.toml
└── templates/
    └── default.docx
```

The application must expand `~` before accessing filesystem paths.

Do not hardcode:

```text
/home/hanuel/...
```

or another user's home directory.

---

# Filesystem Safety

Use `pathlib.Path`.

Avoid manual string concatenation for filesystem paths.

Prefer:

```python
subject_dir / "u-4" / filename
```

over:

```python
f"{subject_dir}/u-4/{filename}"
```

Validate paths and filenames before writing.

Do not allow user-provided names to create unexpected paths through values such as:

```text
../../file
```

---

# Error Handling

Errors should be understandable to the user.

Bad:

```text
sqlite3.IntegrityError: UNIQUE constraint failed...
```

Good:

```text
No se pudo crear la actividad porque ya existe una actividad con ese identificador.
```

Internal exceptions may still be logged or exposed in debug/development mode.

Do not silently swallow exceptions.

---

# Architecture

Keep responsibilities separated.

A reasonable initial structure is:

```text
src/
└── uni/
    ├── __main__.py
    ├── cli.py
    ├── config.py
    ├── database.py
    ├── models.py
    ├── parser.py
    ├── normalizer.py
    ├── subjects.py
    ├── activities.py
    └── documents.py
```

This structure is a guideline, not a requirement.

Avoid creating a module merely because a file exists in this example.

Responsibilities should remain conceptually separated:

### `cli`

User interaction and command dispatch.

### `parser`

Blackboard text parsing.

Must not create files or directly manipulate the CLI.

### `normalizer`

Names, slugs, dates, and other canonical representations.

### `database`

SQLite connection, schema, queries, and persistence.

### `subjects`

Subject creation and metadata management.

### `activities`

Activity creation, lookup, duplicate detection, and updates.

### `documents`

DOCX creation, modification, and renaming.

### `config`

Configuration loading and defaults.

---

# Testing

The parser is the most important component to test.

Tests should include:

* one activity
* multiple activities
* multiple units
* resources mixed with activities
* activities with different types
* activity names with accents
* dates in Blackboard format
* repeated imports
* duplicate activities
* activities with the same name
* text before the first activity
* irrelevant Blackboard content between activities
* activity instructions
* activities without due dates

Parser tests should use real examples copied from Blackboard whenever possible.

Do not make tests depend on network access.

DOCX tests should verify that:

* the file is created
* the document opens correctly
* expected metadata/title exists
* existing template formatting is preserved as much as practical
* renaming does not lose the document

---

# Development Priorities

Implement in this order:

1. Configuration and filesystem paths.
2. Subject creation.
3. SQLite schema.
4. Blackboard activity parser.
5. Activity persistence.
6. DOCX generation.
7. Idempotent `uni add`.
8. Listing subjects and activities.
9. Editing/renaming activities.
10. Improved parsing of assignment instructions.
11. Tests and edge cases.
12. UX improvements.

Do not implement advanced features before the basic workflow works reliably.

---

# Non-Goals

The initial version should **not**:

* connect to Blackboard
* scrape Blackboard
* use Blackboard APIs
* use an LLM to parse assignments
* require an internet connection
* use PostgreSQL
* create a web application
* synchronize data with a cloud service
* attempt to understand every type of Blackboard content
* automatically complete assignments
* overwrite the student's work

These may be considered later, but they are outside the initial scope.

---

# Expected Core Workflow

The complete intended workflow is:

```text
uni new
    ↓
Create subject
    ↓
uni add
    ↓
Paste Blackboard content
    ↓
Parse activities
    ↓
Compare with SQLite
    ↓
Show existing/new activities
    ↓
Confirm creation
    ↓
Create unit directories
    ↓
Create DOCX files
```

Later:

```text
uni add
    ↓
Paste updated Blackboard content
    ↓
Detect existing activities
    ↓
Detect new activities
    ↓
Create only new documents
```

And:

```text
uni edit
    ↓
Select subject
    ↓
Select activity
    ↓
Modify metadata
    ↓
Update database
    ↓
Rename/update document when required
```

The central goal is reliability: **the tool should make university assignment organization automatic without becoming another system that the user has to constantly maintain.**
