import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from uni.normalizer import (  # noqa: E402
    formato_es,
    nombre_archivo_entregable,
    normalizar_titulo,
    parse_fecha,
    partes_identidad,
    pascal_case,
    slugify,
)


class TestNormalizarTitulo:
    def test_minusculas_con_roman_final(self):
        assert normalizar_titulo("matemática básica i") == "Matemática Básica I"

    def test_mayusculas(self):
        assert normalizar_titulo("MATEMÁTICA BÁSICA I") == "Matemática Básica I"

    def test_mixto(self):
        assert normalizar_titulo("MaTeMáTiCa BáSiCa I") == "Matemática Básica I"

    def test_persona(self):
        assert normalizar_titulo("juan pérez") == "Juan Pérez"
        assert normalizar_titulo("JUAN PÉREZ") == "Juan Pérez"

    def test_conectores_en_minuscula_salvo_primero(self):
        assert normalizar_titulo("expresión de conjuntos") == "Expresión de Conjuntos"
        assert normalizar_titulo("historia social dominicana") == "Historia Social Dominicana"

    def test_conserva_acentos(self):
        assert normalizar_titulo("lengua española") == "Lengua Española"
        assert normalizar_titulo("desarrollo sostenible") == "Desarrollo Sostenible"


class TestSlugify:
    def test_basico(self):
        assert slugify("Matemática Básica I") == "matematica_basica_i"

    def test_signos(self):
        assert slugify("¿Qué es la lógica?") == "que_es_la_logica"

    def test_vacio_seguro(self):
        assert slugify("!!!") == ""

    def test_colapsa_separadores(self):
        assert slugify("A  --  B") == "a_b"


class TestNombreArchivoEntregable:
    def test_pascal_case(self):
        assert pascal_case("Expresión de Conjuntos") == "ExpresionDeConjuntos"
        assert pascal_case("Actividad 2") == "Actividad2"
        assert pascal_case("¿Qué es la lógica?") == "QueEsLaLogica"
        assert pascal_case("!!!") == ""

    def test_partes_identidad(self):
        assert partes_identidad("Hanuel José Martínez Guzmán") == ("Hanuel", "Martínez")
        assert partes_identidad("Juan Pérez") == ("Juan", "Pérez")
        assert partes_identidad("") == ("", "")

    def test_nomenclatura_completa(self):
        assert (
            nombre_archivo_entregable("Esquematizar", "Hanuel José Martínez Guzmán")
            == "Martinez-Hanuel-Esquematizar"
        )

    def test_nombre_con_acentos_y_conectores(self):
        assert (
            nombre_archivo_entregable(
                "Expresión de Conjuntos", "Hanuel José Martínez Guzmán"
            )
            == "Martinez-Hanuel-ExpresionDeConjuntos"
        )

    def test_sin_estudiante_solo_actividad(self):
        assert nombre_archivo_entregable("Esquematizar", "") == "Esquematizar"

    def test_fallback_sin_titulo(self):
        assert nombre_archivo_entregable("", "", fallback="actividad_3") == "Actividad3"


class TestFechas:
    def test_formato_blackboard(self):
        assert parse_fecha("31/8/26") == date(2026, 8, 31)

    def test_completa(self):
        assert parse_fecha("31/08/2026") == date(2026, 8, 31)

    def test_guiones(self):
        assert parse_fecha("31-08-2026") == date(2026, 8, 31)

    def test_iso(self):
        assert parse_fecha("2026-08-31") == date(2026, 8, 31)

    def test_texto_espanol(self):
        assert parse_fecha("31 de agosto de 2026") == date(2026, 8, 31)

    def test_invalida(self):
        assert parse_fecha("32/13/26") is None
        assert parse_fecha("hola") is None
        assert parse_fecha("") is None

    def test_formato_es(self):
        assert formato_es(date(2026, 8, 31)) == "31 de agosto de 2026"
