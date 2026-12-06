"""
Tests de la interrupción: callar a KALIX de verdad.

Reproducen la secuencia exacta que falló en uso real:

    yo:    dime quién fue Nikola Tesla
    kalix: (pensando con Gemini...)
    yo:    hola                         <- el micro pilla algo mientras piensa
    kalix: Nikola Tesla fue...          <- y luego contesta las DOS cosas
    yo:    abre Spotify
    kalix: (abre Spotify PERO sigue hablando de Tesla)

Dos fallos distintos, con causas distintas:

1. Mientras KALIX espera a la IA está mudo y con el micrófono abierto. No
   hay eco propio que filtrar, así que cualquier ruido de la habitación se
   transcribía y entraba en la cola. Al terminar, KALIX contestaba una cosa
   detrás de otra: el bucle.

2. El candado de audio hace COLA. Cortar la frase que sonaba solo liberaba
   el candado, y la siguiente respuesta -ya generada y esperando turno-
   arrancaba de inmediato. El usuario cortaba a KALIX y KALIX seguía
   hablando.
"""
import sys
import threading
import time
from pathlib import Path

import pytest
from PyQt6.QtCore import Qt

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tests import arnes  # noqa: E402

import voice_engine  # noqa: E402


@pytest.fixture
def kalix():
    """Un despachador que apunta lo que se le manda ejecutar, sin hacerlo."""
    despachador = arnes.nuevo_despachador()
    despachador.atendidos = []
    despachador.consola = []
    despachador.terminal_signal.connect(despachador.consola.append,
                                        Qt.ConnectionType.DirectConnection)
    despachador.procesar_comando = lambda texto, origen="voz": \
        despachador.atendidos.append(texto)
    return despachador


class TestPuertaDelPensando:
    """Mientras espera a la IA, solo se escucha "cancelar"."""

    def test_lo_que_se_oiga_mientras_piensa_se_ignora(self, kalix):
        kalix.pensando = True
        assert kalix.encolar("hola") is None
        assert kalix.encolar("qué hora es") is None
        assert kalix._cola.qsize() == 0

    def test_y_se_dice_por_qué(self, kalix):
        """
        Descartarlo en silencio sería peor: el usuario no sabría si KALIX
        no le oyó o le ignoró.
        """
        kalix.pensando = True
        kalix.encolar("hola")
        assert any("Ignoré" in linea and "hola" in linea
                   for linea in kalix.consola)

    def test_cancelar_sí_pasa(self, kalix):
        """La única palabra que atraviesa la puerta."""
        kalix.pensando = True
        assert kalix.encolar("cancelar") is None   # se atiende como corte
        assert kalix._turno > 0                    # y pasa de turno

    @pytest.mark.parametrize("frase", ["cancela", "para", "cállate",
                                       "Cancelar.", "kalix cancela"])
    def test_las_variantes_del_corte_también(self, kalix, frase):
        kalix.pensando = True
        turno_antes = kalix._turno
        kalix.encolar(frase)
        assert kalix._turno > turno_antes, f"'{frase}' no cortó"

    def test_lo_escrito_a_mano_no_se_ignora(self, kalix):
        """
        La puerta es para el micrófono. Escribir en la barra de comandos es
        deliberado: ahí no hay ruido de habitación que filtrar.
        """
        kalix.pensando = True
        assert kalix.encolar("qué hora es", origen="texto") is not None

    def test_si_ademas_esta_hablando_la_puerta_no_se_aplica(self, kalix):
        """
        Los dos estados coinciden a menudo: mientras una respuesta suena en
        su hilo, el trabajador ya está pensando el comando siguiente. Si la
        puerta ganara ahí, interrumpir una respuesta larga sería imposible
        justo cuando más falta hace.
        """
        kalix.pensando = True
        kalix.voice.is_speaking = True
        assert kalix.encolar("abre spotify") is not None

    def test_con_kalix_libre_todo_entra_normal(self, kalix):
        assert kalix.encolar("qué hora es") is not None
        assert kalix._cola.qsize() == 1


class TestElTurnoCaduca:
    def test_listen_ya_callo_pero_la_pregunta_invalida_el_turno_anterior(self, kalix):
        from voice_engine import TextoEscuchado
        with kalix._pensando_con_ia() as turno:
            kalix.voice.is_speaking = False
            comando = kalix.encolar(TextoEscuchado("quién fue Marie Curie", interrumpio=True))
            assert comando is not None
            assert not kalix._turno_vigente(turno)

    def test_el_corte_ya_ejecutado_por_listen_no_acaba_como_comando(self, kalix):
        from voice_engine import TextoEscuchado
        kalix.voice.is_speaking = False
        antes = kalix._turno
        assert kalix.encolar(TextoEscuchado("para", interrumpio=True)) is None
        assert kalix._turno > antes
        assert kalix._cola.qsize() == 0

    def test_el_texto_manual_no_hereda_metadatos_del_microfono(self, kalix):
        from voice_engine import TextoEscuchado
        kalix.pensando = True
        antes = kalix._turno
        assert kalix.encolar(TextoEscuchado("qué hora es", interrumpio=True), origen="texto") is not None
        assert kalix._turno == antes

    """
    Una respuesta que llega tarde ya no interesa.

    No se puede matar una petición HTTP desde otro hilo, así que la
    petición termina igual; lo que se descarta es su resultado.
    """

    def test_cancelar_invalida_lo_que_estaba_en_vuelo(self, kalix):
        with kalix._pensando_con_ia() as turno:
            kalix.cancelar_en_curso()
        assert not kalix._turno_vigente(turno)

    def test_una_orden_nueva_mientras_habla_también(self, kalix):
        """
        El caso de Spotify: cortar borra la respuesta, no la baja de volumen.

        Es el estado real en el que ocurrió: KALIX recitando lo de Tesla en
        su hilo y el trabajador pensando ya el comando siguiente.
        """
        kalix.voice.is_speaking = True
        with kalix._pensando_con_ia() as turno:
            assert kalix.encolar("abre spotify") is not None
        assert not kalix._turno_vigente(turno)

    def test_sin_interrupcion_el_turno_sigue_vigente(self, kalix):
        with kalix._pensando_con_ia() as turno:
            pass
        assert kalix._turno_vigente(turno)

    def test_el_estado_pensando_se_suelta_aunque_falle(self, kalix):
        """
        Si la IA revienta y 'pensando' se quedara en True, KALIX se volvería
        sordo para siempre: la puerta descartaría todo lo que oyera.
        """
        with pytest.raises(RuntimeError):
            with kalix._pensando_con_ia():
                raise RuntimeError("la IA falló")
        assert kalix.pensando is False


class TestCancelarReabreElMicrofonoEnElActo:
    """
    El fallo que se vio usándolo: cancelar dejaba el micrófono cerrado.

        >>> [SISTEMA] 🛑 Cortado.
        >>> [PENSANDO] 🔇 Ignoré «dime quién fue Isaac Newton»...

    La petición HTTP sigue viva en su hilo después de cancelar, así que un
    `pensando` que solo se apagaba en el `finally` no se apagaba hasta que
    Gemini contestaba, varios segundos más tarde. Todo ese rato la puerta
    seguía cerrada.
    """

    def test_pensando_se_apaga_aunque_la_peticion_siga_viva(self, kalix):
        with kalix._pensando_con_ia():
            assert kalix.pensando
            kalix.cancelar_en_curso()
            # Seguimos DENTRO del with: la llamada a la IA no ha vuelto.
            assert not kalix.pensando, "la puerta sigue cerrada tras cancelar"

    def test_la_pregunta_siguiente_entra(self, kalix):
        with kalix._pensando_con_ia():
            kalix.cancelar_en_curso()
            assert kalix.encolar("dime quien fue isaac newton") is not None

    def test_una_peticion_vieja_que_acaba_tarde_no_abre_la_puerta(self, kalix):
        """
        La carrera del arreglo: si la vieja apagara la bandera al terminar,
        dejaría entrar ruido mientras la pregunta NUEVA espera a la IA.
        """
        gestor_viejo = kalix._pensando_con_ia()
        gestor_viejo.__enter__()

        kalix.cancelar_en_curso()          # el usuario corta
        gestor_nuevo = kalix._pensando_con_ia()
        gestor_nuevo.__enter__()           # y pregunta otra cosa
        assert kalix.pensando

        gestor_viejo.__exit__(None, None, None)   # ahora vuelve Gemini
        assert kalix.pensando, "la petición vieja abrió la puerta al terminar"

        gestor_nuevo.__exit__(None, None, None)
        assert not kalix.pensando

    def test_el_descarte_se_anuncia_una_vez_y_al_cortar(self, kalix):
        """
        Antes lo decían dos sitios, y el segundo llegaba cuando Gemini
        contestaba: aparecía en la consola DESPUÉS de la pregunta siguiente
        y parecía referirse a ella.
        """
        with kalix._pensando_con_ia() as turno:
            kalix.cancelar_en_curso()

        avisos = [l for l in kalix.consola if "Descarto" in l or "descartada" in l]
        assert len(avisos) == 1, kalix.consola
        # y va antes del "Cortado", no después
        assert kalix.consola.index(avisos[0]) < next(
            i for i, l in enumerate(kalix.consola) if "Cortado" in l)
        assert not kalix._turno_vigente(turno)

    def test_sin_nada_pensando_no_se_anuncia_ningun_descarte(self, kalix):
        kalix.cancelar_en_curso()
        assert not any("Descarto" in l for l in kalix.consola)


class VozDeMentira(voice_engine.VoiceEngine):
    """
    Un motor de voz sin altavoces que respeta el contador de cortes.

    Reproduce lo que importa de speak_blocking(): la foto del contador al
    encargar la frase, la cola del candado, y la comprobación al entrar.
    """

    def __init__(self):
        self.dichas = []
        self.is_speaking = False
        self._corte_id = 0
        self._audio_lock = threading.Lock()
        self.puede_terminar = threading.Event()

    def speak_blocking(self, texto):
        corte_al_encargar = self._corte_id
        with self._audio_lock:
            if self._corte_id != corte_al_encargar:
                return  # nos cortaron mientras esperábamos turno
            self.is_speaking = True
            self.dichas.append(texto)
            self.puede_terminar.wait(timeout=2)
            self.is_speaking = False

    def stop_audio(self):
        self._corte_id += 1
        self.is_speaking = False
        self.puede_terminar.set()


class TestLaColaDelCandadoSeVacia:
    """
    El fallo de fondo del "siguió hablando".

    Con la foto del contador tomada DENTRO del candado, la respuesta que
    esperaba turno leía el valor de después del corte, se daba por vigente
    y arrancaba en cuanto la interrumpida soltaba el candado.
    """

    def test_cortar_descarta_lo_que_esperaba_turno(self):
        voz = VozDeMentira()

        primera = threading.Thread(
            target=voz.speak_blocking, args=("Nikola Tesla fue...",))
        primera.start()
        # Esperamos a que la primera tenga el candado de verdad.
        for _ in range(200):
            if voz.is_speaking:
                break
            time.sleep(0.005)

        # La segunda respuesta ya está encargada y hace cola.
        segunda = threading.Thread(
            target=voz.speak_blocking, args=("respuesta al hola",))
        segunda.start()
        time.sleep(0.05)

        voz.stop_audio()   # el usuario dice "abre spotify"

        primera.join(2)
        segunda.join(2)

        assert voz.dichas == ["Nikola Tesla fue..."], (
            "la respuesta que esperaba turno se dijo igual: "
            f"{voz.dichas}")

    def test_lo_pedido_despues_del_corte_sí_se_dice(self):
        """
        El corte no puede dejar a KALIX mudo: lo que se encargue DESPUÉS
        toma una foto nueva del contador y se dice normalmente.
        """
        voz = VozDeMentira()
        voz.puede_terminar.set()

        voz.speak_blocking("respuesta larga")
        voz.stop_audio()
        voz.speak_blocking("Abriendo Spotify")

        assert voz.dichas == ["respuesta larga", "Abriendo Spotify"]
