"""
Tests de la cola de comandos (Paso 5).

Lo que se prueba es que escuchar y ejecutar hayan dejado de ser lo mismo.
Antes, run() llamaba a procesar_comando() en el propio hilo del
micrófono: mientras Gemini tardaba cuatro segundos, KALIX no oía nada.
Los comandos escritos sí iban en un hilo aparte; los hablados, que son
los que importan, no.
"""
import sys
import threading
import time
from pathlib import Path

import pytest
from PyQt6.QtCore import Qt

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tests import arnes  # noqa: E402

Estado = arnes.kalix_neural.Estado


@pytest.fixture
def kalix():
    """Un despachador con la ejecución espiada, sin arrancar el micrófono."""
    despachador = arnes.nuevo_despachador()
    despachador.atendidos = []
    despachador.eventos = []

    # DirectConnection a propósito: por defecto Qt ENCOLA las señales que se
    # emiten desde otro hilo, para entregarlas en el bucle de la GUI. Eso es
    # lo correcto en la aplicación real -tocar widgets fuera del hilo
    # principal revienta-, pero en un test no hay bucle que las entregue y
    # los avisos del trabajador no llegarían nunca.
    despachador.comando_signal.connect(
        lambda ident, texto, estado: despachador.eventos.append((texto, estado)),
        Qt.ConnectionType.DirectConnection)

    def registrar(texto, origen="voz"):
        despachador.atendidos.append(texto)

    despachador.procesar_comando = registrar
    return despachador


def vaciar(despachador, timeout=2.0):
    """Arranca el trabajador, espera a que agote la cola y lo para."""
    hilo = threading.Thread(target=despachador._worker_comandos, daemon=True)
    hilo.start()
    despachador._cola.join()
    despachador.running = False
    despachador._cola.put(None)
    hilo.join(timeout)


class TestEncolar:
    def test_encolar_no_ejecuta_nada_todavia(self, kalix):
        """El punto entero del paso: apuntar es instantáneo."""
        kalix.encolar("qué hora es")
        assert kalix.atendidos == []
        assert kalix._cola.qsize() == 1

    def test_el_trabajador_los_atiende_en_orden(self, kalix):
        for frase in ["qué hora es", "sube el volumen", "abre chrome"]:
            kalix.encolar(frase)

        vaciar(kalix)

        assert kalix.atendidos == ["qué hora es", "sube el volumen", "abre chrome"]

    def test_ignora_el_ruido_del_reconocedor(self, kalix):
        """listen() devuelve "" o cosas de dos letras cuando no entiende."""
        for basura in ["", None, "  ", "ah"]:
            assert kalix.encolar(basura) is None
        assert kalix._cola.qsize() == 0

    def test_la_voz_y_el_texto_comparten_cola(self, kalix):
        """
        Antes el texto lanzaba su propio hilo y podía pelearse con la voz
        por el micrófono y el dictado.
        """
        kalix.encolar("qué hora es", origen="voz")
        kalix.procesar_comando_manual("sube el volumen")

        assert kalix._cola.qsize() == 2


class TestEstados:
    def test_cada_comando_recorre_su_ciclo(self, kalix):
        kalix.encolar("qué hora es")
        vaciar(kalix)

        assert kalix.eventos == [
            ("qué hora es", Estado.ENCOLADO),
            ("qué hora es", Estado.EJECUTANDO),
            ("qué hora es", Estado.TERMINADO),
        ]

    def test_un_comando_que_revienta_queda_como_fallido(self, kalix):
        def explotar(texto, origen="voz"):
            raise RuntimeError("boom")

        kalix.procesar_comando = explotar
        kalix.encolar("comando maldito")
        vaciar(kalix)

        assert ("comando maldito", Estado.FALLIDO) in kalix.eventos

    def test_un_fallo_no_se_lleva_por_delante_al_siguiente(self, kalix):
        """Lo importante: el trabajador sobrevive y sigue atendiendo."""
        atendidos = []

        def explotar_la_primera(texto, origen="voz"):
            atendidos.append(texto)
            if len(atendidos) == 1:
                raise RuntimeError("boom")

        kalix.procesar_comando = explotar_la_primera
        kalix.encolar("la que falla")
        kalix.encolar("la que sigue")
        vaciar(kalix)

        assert atendidos == ["la que falla", "la que sigue"]


class TestCorte:
    def test_para_vacia_la_cola_sin_entrar_en_ella(self, kalix):
        """
        La razón de que el corte se atienda en encolar() y no en la cola:
        si entrara en ella, esperaría detrás del comando lento que
        precisamente se quiere cortar.
        """
        kalix.encolar("descarga el video de algo largo")
        kalix.encolar("resume la pantalla")
        assert kalix._cola.qsize() == 2

        assert kalix.encolar("para") is None
        assert kalix._cola.qsize() == 0

    def test_los_descartados_se_anuncian_como_cancelados(self, kalix):
        kalix.encolar("qué hora es")
        kalix.encolar("para")

        assert ("qué hora es", Estado.CANCELADO) in kalix.eventos

    def test_sin_nada_en_marcha_cancela_es_un_comando_normal(self, kalix):
        """
        Con la cola vacía, "cancela" sigue significando lo de siempre:
        descartar la acción pendiente de confirmar. Por eso entra en la
        cola en vez de tratarse como corte.
        """
        comando = kalix.encolar("cancela")

        assert comando is not None
        assert kalix._cola.qsize() == 1

    def test_corta_aunque_la_cola_este_vacia_si_esta_hablando(self, kalix):
        kalix.voice.is_speaking = True
        assert kalix.encolar("cállate") is None


class TestNoBloquea:
    def test_escuchar_no_espera_a_que_termine_el_comando(self, kalix):
        """
        La prueba del paso. Con un comando que tarda medio segundo, encolar
        diez tiene que ser instantáneo: si encolar bloqueara, tardaría
        cinco segundos y el micrófono estaría sordo todo ese rato.
        """
        kalix.procesar_comando = lambda texto, origen="voz": time.sleep(0.05)

        hilo = threading.Thread(target=kalix._worker_comandos, daemon=True)
        hilo.start()

        arranque = time.perf_counter()
        for i in range(10):
            kalix.encolar(f"comando numero {i}")
        encolar_tardo = time.perf_counter() - arranque

        assert encolar_tardo < 0.05, (
            f"encolar 10 comandos tardó {encolar_tardo:.3f}s: está bloqueando")

        kalix._cola.join()
        kalix.running = False
        kalix._cola.put(None)
        hilo.join(2.0)
