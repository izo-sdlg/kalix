"""
Tests del emparejado insensible a tildes.

El transcriptor no es fiable con los acentos escritos: entrega "apagate"
tan a menudo como "apágate", y son la misma palabra dicha igual de bien.
El despachador comparaba literalmente, y eso tenía dos consecuencias:

  1. 24 frases disparadoras eran inalcanzables al perderse la tilde.
  2. Peor: "apagate" no casaba con el apagado de emergencia y caía en
     `iot_dispositivo`, que intentaba apagar un aparato de la casa
     llamado "te". Una orden bien reconocida hacía otra cosa, en silencio.

Medido sobre 36 órdenes cortas (dos voces, tres niveles de ruido): de
20/36 disparos correctos a 28/36 con este cambio y el del `initial_prompt`.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from kalix_intenciones import Intencion, normalizar, sin_tildes  # noqa: E402
from tests import arnes  # noqa: E402


@pytest.fixture(scope="module")
def kalix():
    """Un despachador con colaboradores dobles. No toca hardware."""
    return arnes.nuevo_despachador()



class TestSinTildes:
    @pytest.mark.parametrize("con,sin", [
        ("apágate", "apagate"),
        ("cállate", "callate"),
        ("detén el piloto", "deten el piloto"),
        ("qué hora es", "que hora es"),
        ("BÚSCAME", "BUSCAME"),
        ("pingüino", "pinguino"),
    ])
    def test_quita_tildes_y_dieresis(self, con, sin):
        assert sin_tildes(con) == sin

    @pytest.mark.parametrize("palabra", ["año", "añade", "pestaña", "niño",
                                         "mañana", "ÑU"])
    def test_la_eñe_se_conserva(self, palabra):
        """
        La ñ no es una tilde: es una letra que distingue palabras
        ("año"/"ano"). Y se comprobó que Whisper la produce de forma
        fiable en español, así que no hay motivo para plancharla.
        """
        assert sin_tildes(palabra) == palabra

    def test_texto_vacio(self):
        assert sin_tildes("") == ""
        assert sin_tildes(None) == ""


class TestNormalizarNoRecorta:
    """
    normalizar() NO hace strip, y eso es deliberado.

    Media docena de frases terminan en espacio a propósito ("recuerda que ",
    "escribe ") para exigir que venga algo detrás, y `requiere` usa piezas
    como " a " donde los espacios SON la condición.
    """

    def test_conserva_los_espacios_de_los_bordes(self):
        assert normalizar(" a ") == " a "
        assert normalizar("recuerda que ") == "recuerda que "

    def test_una_pieza_requerida_sigue_exigiendo_sus_espacios(self):
        i = Intencion(id="x", prioridad=1, handler=lambda *a: None,
                      frases=["renombra el archivo"], requiere=[" a "])
        assert i.casa("renombra el archivo notas a apuntes")
        # Sin el " a " no casa. Si normalizar recortara, la pieza sería "a"
        # y aparecería dentro de "renombrA", haciendo casar esto.
        assert not i.casa("renombra el archivo notas")

    def test_la_frase_con_espacio_final_sigue_exigiendo_argumento(self):
        i = Intencion(id="x", prioridad=1, handler=lambda *a: None,
                      frases=["recuerda que "])
        assert i.casa("recuerda que mi cumpleaños es en marzo")
        assert not i.casa("recuerda que")


class TestCasaSinTildes:
    def test_la_frase_acentuada_casa_con_la_transcripcion_sin_acento(self):
        i = Intencion(id="x", prioridad=1, handler=lambda *a: None,
                      frases=["detén el piloto"])
        assert i.casa("detén el piloto")
        assert i.casa("deten el piloto")

    def test_y_al_reves(self):
        i = Intencion(id="x", prioridad=1, handler=lambda *a: None,
                      frases=["deten el piloto"])
        assert i.casa("detén el piloto")

    @pytest.mark.parametrize("modo,frase,dicho", [
        ("contiene", "qué hora es", "oye que hora es ahora"),
        ("empieza", "búscame", "buscame gatos"),
        ("exacto", "adelante", "adelante"),
        ("todas", "agend", "agenda la macro"),
    ])
    def test_funciona_en_los_cuatro_modos(self, modo, frase, dicho):
        frases = [frase, "macro"] if modo == "todas" else [frase]
        i = Intencion(id="x", prioridad=1, handler=lambda *a: None,
                      frases=frases, modo=modo)
        assert i.casa(dicho)

    def test_excluye_tambien_ignora_tildes(self):
        i = Intencion(id="x", prioridad=1, handler=lambda *a: None,
                      frases=["apaga el equipo"],
                      excluye=["equipo de música"])
        assert i.casa("apaga el equipo")
        assert not i.casa("apaga el equipo de musica")

    def test_las_frases_duplicadas_se_colapsan(self):
        i = Intencion(id="x", prioridad=1, handler=lambda *a: None,
                      frases=["olvídalo", "olvidalo", "déjalo"])
        assert len(i._frases_norm) == 2


class TestApagadoDeEmergencia:
    """
    El kill switch mata el proceso, así que su emparejado se mira aparte.
    """

    @pytest.mark.parametrize("frase", [
        "apágate", "apagate", "Apágate.", "APAGATE",
        "desconéctate", "desconectate", "cierra el sistema",
    ])
    def test_dispara_con_y_sin_tilde(self, kalix, frase):
        assert kalix._es_apagado_de_emergencia(frase.lower())

    @pytest.mark.parametrize("frase", [
        "cómo se dice apágate en inglés",
        "qué significa desconéctate",
        "busca en internet apagate en latín",
        "no quiero que te apagues",
        "recuerda que odio cuando cierra el sistema solo",
    ])
    def test_no_dispara_por_una_subcadena_suelta(self, kalix, frase):
        """
        Antes era `"apágate" in texto_lower`: cualquier frase que
        contuviera la palabra mataba el proceso. Preguntarle qué significa
        apagaba KALIX. Al aflojar el emparejado con las tildes, dejar
        además la subcadena suelta habría multiplicado el riesgo.
        """
        assert not kalix._es_apagado_de_emergencia(frase)

    def test_admite_lo_que_venga_detras(self, kalix):
        """"apágate ya" o "apágate por favor" siguen siendo la orden."""
        assert kalix._es_apagado_de_emergencia("apagate ya")
        assert kalix._es_apagado_de_emergencia("apágate por favor")


class TestLoQueAntesEraInalcanzable:
    """Las frases que la tilde dejaba muertas, con el destino que les toca."""

    @pytest.mark.parametrize("dicho,intencion", [
        ("deten el piloto", "deten_el_piloto_automatico"),
        ("que tengo pendiente", "que_tengo_pendiente"),
        ("buscame gatos", "busca_en_internet"),
        ("quien soy", "te_acuerdas"),
        ("modo pelicula", "modo_cine"),
        ("traduceme hola", "traduce"),
        ("modo concentracion", "modo_trabajo"),
        ("que dice la pantalla", "lee_mi_pantalla"),
        ("cerrar sesion de windows", "cierra_la_sesion"),
    ])
    def test_ahora_llegan(self, kalix, dicho, intencion):
        resuelta = kalix.registro.resolver(dicho, origen="voz")
        assert resuelta is not None, f"'{dicho}' no la reclama nadie"
        assert resuelta.id == intencion

    def test_ya_no_quedan_frases_duplicadas_en_la_tabla(self, kalix):
        """
        Existían para esquivar a mano el emparejado literal. Con la
        normalización sobran, y dejarlas invita a seguir duplicando.
        """
        assert kalix.registro.frases_redundantes() == []
