"""
Tests de _responder(), la única salida de KALIX hacia el usuario (Paso 3).

Todo lo que KALIX escribe, dice o muestra pasa por aquí. Antes eran 73
sitios repitiendo el mismo par de líneas a mano; ahora es uno solo, y por
eso merece tests propios: un fallo aquí no rompe una intención, las rompe
todas a la vez.

Es además el punto donde entrará el dictado por streaming -empezar a
hablar en la primera coma en vez de esperar la respuesta entera-, así que
conviene tener fijado el contrato actual antes de tocarlo.
"""
import sys
import types
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tests import arnes  # noqa: E402


class VozEspia:
    """Apunta lo que se le manda decir, en vez de decirlo."""

    def __init__(self):
        self.dichos = []

    def speak_blocking(self, texto):
        self.dichos.append(texto)

    def __getattr__(self, nombre):
        return lambda *a, **k: None


class HiloInmediato:
    """Un hilo que ejecuta al instante, para que los tests no dependan del reloj."""

    def __init__(self, target=None, args=(), kwargs=None, daemon=None):
        self._objetivo = target
        self._args = args
        self._kwargs = kwargs or {}

    def start(self):
        self._objetivo(*self._args, **self._kwargs)


@pytest.fixture
def kalix(monkeypatch):
    """Un despachador con la voz espiada y los hilos ejecutando en el sitio."""
    despachador = arnes.nuevo_despachador()
    despachador.voice = VozEspia()

    monkeypatch.setattr(arnes.kalix_neural, "threading",
                        types.SimpleNamespace(Thread=HiloInmediato))

    despachador.consola = []
    despachador.terminal_signal.connect(despachador.consola.append)
    despachador.widgets = []
    despachador.widget_signal.connect(
        lambda *a: despachador.widgets.append(a))
    return despachador


class TestQueSeEscribeYQueSeDice:
    def test_sin_texto_de_voz_dice_lo_mismo_que_escribe(self, kalix):
        """
        Lo mismo, pero SIN la etiqueta de consola: eso es decoración de
        pantalla y el motor de voz la leería en alto.
        """
        kalix._responder("[KALIX]: Listo.")
        assert kalix.consola == ["[KALIX]: Listo."]
        assert kalix.voice.dichos == ["Listo."]

    def test_con_texto_de_voz_los_separa(self, kalix):
        """
        El caso del portapapeles: se escribe todo, se dicta un resumen.
        """
        kalix._responder("[KALIX]: " + "x" * 5000, "Te lo dejo en pantalla.")
        assert kalix.consola[0].startswith("[KALIX]: xxx")
        assert kalix.voice.dichos == ["Te lo dejo en pantalla."]

    def test_habla_sin_escribir(self, kalix):
        """Los anuncios previos a una tarea larga: 'Enfocando mi visión.'"""
        kalix._responder(texto_voz="Enfocando mi visión.")
        assert kalix.consola == []
        assert kalix.voice.dichos == ["Enfocando mi visión."]

    def test_escribe_sin_hablar_con_voz_vacia(self, kalix):
        kalix._responder("[KALIX]: volcado largo", texto_voz="")
        assert kalix.consola == ["[KALIX]: volcado largo"]
        assert kalix.voice.dichos == []

    def test_sin_nada_que_decir_no_dice_nada(self, kalix):
        kalix._responder()
        assert kalix.consola == []
        assert kalix.voice.dichos == []


class TestLaEtiquetaDeConsolaNoSeDicta:
    """
    El bug que hacía que KALIX se presentara antes de cada respuesta.

    Nadie había escrito "di tu nombre": lo que pasaba es que el dictado por
    defecto es lo mismo que se escribe, y lo que se escribe empieza por
    "[KALIX]:". El motor de voz no ignora esa etiqueta, la LEE, así que
    "quién es Michael Jackson" se contestaba con "KALIX: Michael Jackson
    fue...". Lo mismo con ">>> [SISTEMA]" y compañía.
    """

    @pytest.mark.parametrize("escrito,dicho", [
        ("[KALIX]: Michael Jackson fue un cantante.",
         "Michael Jackson fue un cantante."),
        ("[KALIX (Gmail)]:\nTienes 3 correos.", "Tienes 3 correos."),
        ("[KALIX (Terminal)]:\nhecho", "hecho"),
        (">>> [SISTEMA] Reactivado.", "Reactivado."),
        (">>> [LECTOR] Hola mundo", "Hola mundo"),
        (">>> [HIPOCAMPO] Vector almacenado", "Vector almacenado"),
    ])
    def test_la_etiqueta_se_escribe_pero_no_se_dice(self, escrito, dicho, kalix):
        kalix._responder(escrito)
        assert kalix.consola == [escrito]
        assert kalix.voice.dichos == [dicho]

    def test_un_corchete_con_contenido_de_verdad_se_respeta(self, kalix):
        """
        Solo se recorta lo que parece una etiqueta: corta y al principio.
        Un texto que empiece por un corchete largo se dicta entero.
        """
        largo = "[esto es una frase entre corchetes bastante larga] y sigue"
        kalix._responder(largo)
        assert kalix.voice.dichos == [largo]

    def test_una_respuesta_que_es_solo_etiqueta_no_se_dicta(self, kalix):
        kalix._responder("[KALIX]:")
        assert kalix.consola == ["[KALIX]:"]
        assert kalix.voice.dichos == []

    def test_acepta_algo_que_no_sea_texto(self, kalix):
        kalix._responder(texto_voz=42)
        assert kalix.voice.dichos == ["42"]

    def test_lo_escrito_conserva_el_formato(self, kalix):
        """La consola muestra el markdown; limpiarlo es cosa del motor de voz."""
        kalix._responder("**Importante**")
        assert kalix.consola == ["**Importante**"]


class TestModoBloqueante:
    def test_por_defecto_habla_en_otro_hilo(self, kalix, monkeypatch):
        """
        Que no bloquee es lo que permite seguir escuchando mientras habla.
        Se comprueba viendo que pasa por Thread y no por la llamada directa.
        """
        lanzados = []
        monkeypatch.setattr(
            arnes.kalix_neural, "threading",
            types.SimpleNamespace(
                Thread=lambda **kw: types.SimpleNamespace(
                    start=lambda: lanzados.append(kw["args"][0]))))

        kalix._responder("[KALIX]: hola")
        assert lanzados == ["hola"]

    def test_bloqueante_habla_en_este_hilo(self, kalix, monkeypatch):
        """
        Lo usan el apagado -si no, os._exit mata el proceso antes de que
        suene nada- y las tareas que ya corren en segundo plano.
        """
        monkeypatch.setattr(
            arnes.kalix_neural, "threading",
            types.SimpleNamespace(
                Thread=lambda **kw: pytest.fail(
                    "con bloqueante=True no debe lanzar ningún hilo")))

        kalix._responder("[KALIX]: adiós", bloqueante=True)
        assert kalix.voice.dichos == ["adiós"]


class TestWidget:
    def test_lo_muestra_cuando_se_le_pasa(self, kalix):
        kalix._responder("[KALIX]: hecho",
                         widget=("Captura", "Guardada", "📸", 4000))
        assert kalix.widgets == [("Captura", "Guardada", "📸", 4000)]

    def test_puede_ir_solo_con_voz(self, kalix):
        kalix._responder(texto_voz="Centinela activado.",
                         widget=("Centinela", "Cámara activa", "🛡️", 5000))
        assert kalix.widgets == [("Centinela", "Cámara activa", "🛡️", 5000)]
        assert kalix.consola == []
        assert kalix.voice.dichos == ["Centinela activado."]
