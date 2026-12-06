"""
Tests del banco de pruebas del eco (herramientas/medir_eco.py).

Por qué una herramienta de medida merece tests, otra vez
--------------------------------------------------------
Ya pasó con `comparar_stt.py`: imprimió una tabla impecable de 0/23
porque al motor hueco le faltaba un atributo. Una medición equivocada es
peor que ninguna, porque se actúa sobre ella.

Aquí el riesgo es el mismo con dos caras nuevas:

1. **Que mida otra cosa que KALIX.** `Captura.llegaria_a_la_cola` replica
   la regla de `encolar()`. Si allí cambia el mínimo y aquí no, esta
   herramienta contaría bucles que no existen. Hay un test que compara
   las dos contra el `encolar` de verdad.

2. **Que diga que se cortó cuando no se cortó.** Toda la métrica TIE
   cuelga de leer bien el contador de cortes, y hay un momento delicado:
   la herramienta también llama a `stop_audio()` cuando se le acaba el
   plazo. Si lo mirara después, se aprobaría a sí misma.
"""
import sys
import threading
import time
import types
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "herramientas"))

import medir_eco  # noqa: E402


class VozFalsa:
    """
    Un motor de voz sin altavoces ni micrófono que respeta lo que la
    herramienta mira: el contador de cortes y `is_speaking`.

    `speak_blocking` se queda esperando hasta que alguien la corte o
    hasta que se agote el plazo, igual que una frase larga de verdad.
    """

    def __init__(self):
        self.is_speaking = False
        self._corte_id = 0
        self.dichas = []
        self.apagado = False
        self._fin = threading.Event()

        # Lo que lee cabecera()
        self.habilitada = True
        self.voz_neuronal = "es-MX-DaliaNeural"
        self.tts_volume = 0
        self.tts_rate = 0
        self.motor_stt = "whisper"
        self.whisper_modelo = "small"
        self.whisper_computo = "int8"
        self.palabra_clave_activa = False
        self.comprobar_orden = lambda texto: True
        self.hotwords_ordenes = "cancelar apagate"
        self.umbral_manual = 500
        self.UMBRAL_MULTIPLICADOR_HABLANDO = 2.0
        self.recognizer = types.SimpleNamespace(energy_threshold=500.0,
                                                dynamic_energy_threshold=True)

    def calibrar_entorno(self, segundos=1.0):
        """Con umbral manual KALIX no calibra: se respeta el del Panel."""
        return False, None, float(self.recognizer.energy_threshold)

    def speak_blocking(self, texto):
        self.dichas.append(texto)
        self.is_speaking = True
        self._fin.wait(timeout=3)
        self.is_speaking = False
        self._fin.clear()

    def stop_audio(self):
        self._corte_id += 1
        self.is_speaking = False
        self._fin.set()

    def listen(self, continuous=False):
        time.sleep(0.01)
        return ""

    def shutdown(self):
        self.apagado = True


class ConfigFalsa:
    def __init__(self, **valores):
        self.valores = {"mic_index": -1, "energy_threshold": 0,
                        "palabra_clave_modelo": "hey_jarvis"}
        self.valores.update(valores)

    def get(self, categoria, clave, default=None):
        return self.valores.get(clave, default)


class EscuchaFalsa:
    def __init__(self, capturas=(), ocupada=None, tardo_grabando=None):
        self.capturas = list(capturas)
        self.detenida = False
        self.llamadas = []
        self._ocupada = ocupada
        #: Cuánto duró la llamada a listen() que trajo el texto: grabar la
        #: frase más transcribirla. None = la escucha no lo sabe.
        self._tardo_grabando = tardo_grabando

    def ocupada_en(self, momento):
        return self._ocupada

    def cuando_empezo_a_oir(self, t_salida):
        if self._tardo_grabando is None:
            return None
        return t_salida - self._tardo_grabando

    def entre(self, desde, hasta):
        return [c for c in self.capturas if desde <= c.t <= hasta]

    def todas(self):
        return list(self.capturas)

    def arrancar(self):
        pass

    def detener(self):
        self.detenida = True


# ======================================================================
class TestLaReglaDeLaColaCoincideConKalix:
    """
    Lo que esta herramienta cuenta como "falso comando" tiene que ser lo
    que KALIX metería de verdad en la cola. Ni más ni menos.
    """

    @pytest.mark.parametrize("texto,llega", [
        ("", False),
        ("ab", False),
        ("  ab  ", False),      # se cuenta sin los espacios, como encolar()
        ("abc", True),
        ("abre spotify", True),
    ])
    def test_la_regla_local(self, texto, llega):
        assert medir_eco.Captura(texto).llegaria_a_la_cola is llega

    def test_y_es_la_misma_que_la_de_encolar(self):
        """
        El test que importa: si `encolar()` cambia su mínimo, esto falla
        aquí en vez de en una medición dentro de tres meses.
        """
        from tests import arnes

        despachador = arnes.nuevo_despachador()
        despachador.procesar_comando = lambda texto, origen="voz": None

        corta = "a" * medir_eco.MINIMO_PARA_ENCOLAR
        justa = "a" * (medir_eco.MINIMO_PARA_ENCOLAR + 1)

        assert despachador.encolar(corta) is None, (
            "encolar() acepta algo que la herramienta da por descartado")
        assert despachador.encolar(justa) is not None, (
            "encolar() descarta algo que la herramienta cuenta como bucle")

        assert medir_eco.Captura(corta).llegaria_a_la_cola is False
        assert medir_eco.Captura(justa).llegaria_a_la_cola is True


class TestLaEscucha:
    """El bucle que replica a NeuralThread.run()."""

    def test_solo_apunta_lo_que_trae_texto(self):
        voz = VozFalsa()
        dichas = ["", "  ", "abre spotify", ""]

        def listen(continuous=False):
            time.sleep(0.01)
            return dichas.pop(0) if dichas else ""

        voz.listen = listen
        escucha = medir_eco.Escucha(voz)
        escucha.arrancar()
        time.sleep(0.2)
        escucha.detener()

        assert [c.texto for c in escucha.todas()] == ["abre spotify"]

    def test_un_microfono_roto_no_mata_el_hilo(self):
        """
        Si la escucha muriera, el resto de la medición seguiría corriendo
        y daría cero capturas: un resultado perfecto por estar sorda.
        """
        voz = VozFalsa()
        fallos = []

        def listen(continuous=False):
            fallos.append(1)
            if len(fallos) < 3:
                raise OSError("micrófono desconectado")
            time.sleep(0.01)
            return "sobreviví"

        voz.listen = listen
        escucha = medir_eco.Escucha(voz)
        escucha.arrancar()
        time.sleep(2.5)   # el bucle espera 1 s tras cada fallo
        escucha.detener()

        assert any(c.texto == "sobreviví" for c in escucha.todas())

    def test_apunta_todas_las_llamadas_no_solo_las_que_traen_texto(self):
        """
        La traza necesita también las vacías: una llamada larga que no trajo
        nada es KALIX sordo todo ese rato, y es el sospechoso de que la
        segunda interrupción tarde el triple.
        """
        voz = VozFalsa()
        escucha = medir_eco.Escucha(voz)
        escucha.arrancar()
        time.sleep(0.15)
        escucha.detener()

        assert escucha.llamadas, "no se apuntó ninguna llamada a listen()"
        assert not escucha.capturas, "no debería haber capturas con texto"

    def test_sabe_si_el_microfono_estaba_ocupado(self):
        escucha = medir_eco.Escucha(VozFalsa())
        escucha.llamadas = [(100.0, 118.0, ""), (118.0, 119.0, "")]

        assert escucha.ocupada_en(105.0) == pytest.approx(5.0)
        assert escucha.ocupada_en(99.0) is None
        assert escucha.ocupada_en(200.0) is None

    def test_las_ventanas_recortan_por_tiempo(self):
        escucha = medir_eco.Escucha(VozFalsa())
        vieja = medir_eco.Captura("vieja")
        vieja.t = 100.0
        nueva = medir_eco.Captura("nueva")
        nueva.t = 200.0
        escucha.capturas = [vieja, nueva]

        assert [c.texto for c in escucha.entre(150, 250)] == ["nueva"]
        assert [c.texto for c in escucha.entre(0, 999)] == ["vieja", "nueva"]


class TestUnaRondaDeInterrupcion:
    """
    TIE se decide aquí, y se decide leyendo `_corte_id`. Es la señal
    exacta: subirlo es lo que HACE stop_audio().
    """

    @pytest.fixture(autouse=True)
    def rondas_rapidas(self, monkeypatch):
        monkeypatch.setattr(medir_eco, "SEGUNDOS_ANTES_DE_CORTAR", 0.05)
        monkeypatch.setattr(medir_eco, "SEGUNDOS_MAXIMOS_POR_RONDA", 1.0)

    def test_relectura_pendiente_se_espera_tras_el_corte(self):
        voz = VozFalsa()
        voz.stt_duplex_crudo_experimental = True
        escucha = EscuchaFalsa()
        def entregar():
            while not voz.is_speaking:
                time.sleep(.01)
            time.sleep(.1)
            voz.stop_audio()
            time.sleep(.15)  # El corte ya ocurrió; aún no volvió listen.
            escucha.capturas.append(medir_eco.Captura("abre spotify"))
        hilo = threading.Thread(target=entregar)
        hilo.start()
        ronda = medir_eco._una_ronda(1, 1, "orden", "abre spotify", voz, escucha)
        hilo.join(1)
        assert ronda["corto"] and ronda["bien"]

    def test_en_gracia_pide_despues_de_terminar_sin_exigir_otro_corte(self):
        voz = VozFalsa()
        escucha = EscuchaFalsa()
        def guiar(fase, numero, total, orden):
            if fase == "pedir":
                assert not voz.is_speaking
                escucha.capturas.append(medir_eco.Captura(orden))
        ronda = medir_eco._una_ronda(1, 1, "orden", "qué hora es", voz, escucha,
                                    al_guiar=guiar, en_gracia=True)
        assert ronda["bien"] and not ronda["corto"] and ronda["en_gracia"]
        assert medir_eco.resumen_interrupcion([ronda])["correctas"] == 1

    @staticmethod
    def usuario_dice(voz, escucha, texto):
        """
        Reproduce lo que hace KALIX cuando le hablas encima: `listen()`
        decide que lo oído no es eco, llama a `stop_audio()` y DESPUÉS
        devuelve el texto.

        Ese orden importa para el test: la captura nace cuando la
        escucha la entrega, no antes. Creándola de más antes de empezar
        la ronda caía fuera de la ventana de tiempo, que es exactamente
        lo que la herramienta tiene que descartar.
        """
        def hilo():
            for _ in range(300):
                if voz.is_speaking:
                    break
                time.sleep(0.01)
            time.sleep(0.1)
            voz.stop_audio()
            escucha.capturas.append(medir_eco.Captura(texto))

        threading.Thread(target=hilo, daemon=True).start()

    def test_cuando_el_usuario_corta_cuenta_como_cortado(self):
        voz = VozFalsa()
        escucha = EscuchaFalsa()
        self.usuario_dice(voz, escucha, "abre spotify")

        ronda = medir_eco._una_ronda(1, 1, "orden", "abre spotify",
                                     voz, escucha)

        assert ronda["corto"] is True
        assert ronda["bien"] is True
        assert ronda["latencia"] is not None

    def test_el_aviso_espera_al_audio_y_no_a_la_generacion(self):
        voz = VozFalsa()
        voz.is_playing = False
        empieza_audio = threading.Event()
        avisos = []

        def generar_y_reproducir(texto):
            voz.is_speaking = True
            time.sleep(.15)
            voz.is_playing = True
            empieza_audio.set()
            voz._fin.wait(timeout=1.)
            voz.is_playing = voz.is_speaking = False

        voz.speak_blocking = generar_y_reproducir

        def guiar(fase, numero, total, orden):
            avisos.append(fase)
            if fase == "pedir":
                assert empieza_audio.is_set(), "El aviso se adelantó a la reproducción"
                assert voz.is_playing
                voz.stop_audio()

        medir_eco._una_ronda(1, 1, "orden", "abre spotify", voz,
                             EscuchaFalsa(), al_guiar=guiar)
        assert avisos == ["hablando", "pedir", "terminado"]

    def test_si_no_corta_no_se_apunta_como_corte(self):
        """
        El caso delicado: al agotarse el plazo, la herramienta llama a
        `stop_audio()` para no dejar a KALIX hablando. Si mirara el
        contador DESPUÉS, se aprobaría a sí misma en todas las rondas.
        """
        voz = VozFalsa()
        escucha = EscuchaFalsa()

        ronda = medir_eco._una_ronda(1, 1, "orden", "abre spotify",
                                     voz, escucha)

        assert ronda["corto"] is False, (
            "el stop_audio() de la propia herramienta contó como corte")
        assert voz._corte_id == 1, "la ronda debe dejar de hablar al salir"

    def test_cortar_y_entender_mal_son_cosas_distintas(self):
        """TIE puede acertar y TBI fallar: es el caso que hay que ver."""
        voz = VozFalsa()
        escucha = EscuchaFalsa()
        self.usuario_dice(voz, escucha, "abre esposito")

        ronda = medir_eco._una_ronda(1, 1, "orden", "abre spotify",
                                     voz, escucha)

        assert ronda["corto"] is True
        assert ronda["bien"] is False
        assert ronda["oido"] == "abre esposito"

    def test_las_tildes_no_cuentan_como_fallo(self):
        """Misma regla que comparar_stt: KALIX ya empareja sin ellas."""
        voz = VozFalsa()
        escucha = EscuchaFalsa()
        self.usuario_dice(voz, escucha, "que hora es")

        ronda = medir_eco._una_ronda(1, 1, "orden", "qué hora es",
                                     voz, escucha)
        assert ronda["bien"] is True

    def test_la_latencia_se_parte_en_oirte_y_entenderte(self, capsys):
        """
        Sumadas no dicen nada: "no te oye" y "tarda en entenderte" son dos
        problemas con dos arreglos opuestos -uno es la puerta de energía,
        el otro es la tubería de transcripción-. La traza de la primera
        medición real solo se pudo leer separándolas a mano.
        """
        voz = VozFalsa()
        escucha = EscuchaFalsa(tardo_grabando=2.0)
        self.usuario_dice(voz, escucha, "abre spotify")

        ronda = medir_eco._una_ronda(1, 1, "orden", "abre spotify",
                                     voz, escucha)

        assert ronda["entenderte"] == pytest.approx(2.0)
        assert ronda["oirte"] + ronda["entenderte"] == pytest.approx(
            ronda["latencia"])

    def test_sin_el_dato_no_se_inventa_la_division(self):
        voz = VozFalsa()
        escucha = EscuchaFalsa()          # no sabe cuándo empezó a oír
        self.usuario_dice(voz, escucha, "abre spotify")

        ronda = medir_eco._una_ronda(1, 1, "orden", "abre spotify",
                                     voz, escucha)
        assert ronda["oirte"] is None
        assert ronda["entenderte"] is None
        assert ronda["latencia"] is not None

    def test_se_apunta_si_el_micro_estaba_ocupado(self, capsys):
        """
        Separa "tardaste tú" de "KALIX no podía oírte": si el micrófono ya
        estaba metido en una captura anterior, la latencia no mide lo que
        parece.
        """
        voz = VozFalsa()
        escucha = EscuchaFalsa(ocupada=8.3)
        self.usuario_dice(voz, escucha, "abre spotify")

        ronda = medir_eco._una_ronda(1, 1, "orden", "abre spotify",
                                     voz, escucha)

        assert ronda["ocupado_desde"] == 8.3
        assert "8.3 s ocupado" in capsys.readouterr().out

    def test_una_captura_anterior_a_la_ronda_no_cuenta(self):
        """
        Lo que se oyó ANTES de pedirte el corte no puede apuntarse como
        que cortaste: sería contarse un acierto por el eco de la ronda
        anterior.
        """
        voz = VozFalsa()
        vieja = medir_eco.Captura("abre spotify")
        vieja.t = time.time() - 60
        escucha = EscuchaFalsa([vieja])

        ronda = medir_eco._una_ronda(1, 1, "orden", "abre spotify",
                                     voz, escucha)
        assert ronda["corto"] is False
        assert ronda["oido"] == ""


class TestElMotorMideLoQueKalixHace:
    """
    El fallo que se coló en la primera medición de verdad: el motor se
    montaba sin `comprobar_orden` ni `hotwords_ordenes`, así que
    `_merece_segunda_pasada()` devolvía False siempre y TBI se medía sin
    la relectura con el vocabulario — que es justo la que rescata las
    órdenes cortas, que es justo lo que TBI mide.

    Es el mismo error que ya documentaba comparar_stt.py. Aquí queda
    fijado.
    """

    def test_el_motor_lleva_la_segunda_pasada_cableada(self, monkeypatch):
        voz = VozFalsa()
        voz.comprobar_orden, voz.hotwords_ordenes = None, ""
        monkeypatch.setattr(medir_eco, "VoiceEngine", lambda config: voz)
        monkeypatch.setattr(medir_eco, "ConfigManager", ConfigFalsa)

        montado, _, juez = medir_eco.motor_real(
            types.SimpleNamespace(volumen=None, umbral=500,
                                  multiplicador=None))

        assert montado is voz
        assert montado.comprobar_orden is not None, (
            "sin resolutor no hay segunda pasada y TBI sale más bajo")
        assert montado.hotwords_ordenes
        assert juez is not None

    def test_el_resumen_avisa_pegado_al_numero(self, capsys):
        """
        Pasó de verdad: una sesión corrió sin segunda pasada y el aviso
        quedó enterrado en la cabecera del final. Un TBI medido sin ella no
        es comparable con los demás, así que la advertencia va donde se lee
        el número.
        """
        rondas = [{"tipo": "orden", "orden": "abre spotify", "corto": True,
                   "bien": False, "oido": "eh", "latencia": 5.0,
                   "oirte": None, "entenderte": None, "ocupado_desde": None}]

        medir_eco.resumen_interrupcion(rondas, con_segunda_pasada=False)
        salida = capsys.readouterr().out
        assert "SIN SEGUNDA PASADA" in salida
        assert salida.index("SIN SEGUNDA PASADA") > salida.index("TBI")

        medir_eco.resumen_interrupcion(rondas, con_segunda_pasada=True)
        assert "SIN SEGUNDA PASADA" not in capsys.readouterr().out

    def test_la_cabecera_avisa_si_se_quedo_sin_ella(self):
        """
        Un resultado medido sin segunda pasada no es comparable con uno
        medido con ella. Tiene que verse en las condiciones, no
        adivinarse.
        """
        voz = VozFalsa()
        args = types.SimpleNamespace(etiqueta="x", umbral=None)

        voz.comprobar_orden, voz.hotwords_ordenes = None, ""
        assert "NO" in medir_eco.cabecera(args, voz, ConfigFalsa())

        voz.comprobar_orden, voz.hotwords_ordenes = (lambda t: True), "a b c"
        assert "activa (3 palabras)" in medir_eco.cabecera(args, voz,
                                                           ConfigFalsa())


@pytest.fixture(scope="module")
def juez():
    from comparar_stt import esqueleto_del_nucleo
    esqueleto = esqueleto_del_nucleo()
    assert esqueleto is not None, "sin tabla de intenciones no hay juez"
    return medir_eco.juez_de_aciertos(esqueleto)


class TestElJuezDeAciertos:
    """
    Acertar no es transcribir letra por letra.

    La primera medición real contó «cancela» -> 'cancelar' como fallo, y
    las dos hacen exactamente lo mismo. Contar como fallo algo que
    funciona lleva a arreglar lo que no está roto.

    Pero el perdón tiene un límite muy concreto: solo las órdenes de
    vocabulario cerrado. Las que llevan un argumento dentro se comparan
    letra por letra, porque "abre spotify" y "abre esposito" son la misma
    intención y abren cosas distintas.
    """

    @pytest.mark.parametrize("oido,pedido", [
        ("cancelar", "cancela"),      # el caso que lo destapó
        ("cancela", "cancelar"),
        ("callate", "cállate"),       # la tilde, como siempre
        ("abre spotify", "abre spotify"),
    ])
    def test_lo_que_dispara_la_misma_orden_es_un_acierto(self, juez,
                                                         oido, pedido):
        assert juez(oido, pedido) is True

    @pytest.mark.parametrize("oido,pedido", [
        ("suscríbete", "cállate"),    # el otro fallo real: no es una orden
        ("", "cancela"),
    ])
    def test_lo_que_no_la_dispara_es_un_fallo(self, juez, oido, pedido):
        assert juez(oido, pedido) is False

    def test_la_misma_intencion_con_otro_argumento_no_vale(self, juez):
        """
        Lo encontró este test: «abre esposito» y «abre spotify» resuelven
        a la MISMA intención, porque el argumento va dentro de la frase.
        Perdonarlo sería dar por bueno que KALIX abra otra cosa.
        """
        assert juez("abre esposito", "abre spotify") is False
        assert juez("abre el navegador", "abre spotify") is False

    def test_apagarse_no_vale_como_callarse(self, juez):
        """
        El más importante de todos. Las dos son "una orden que KALIX
        entiende", pero una calla y la otra cierra el programa: darlas
        por equivalentes aprobaría el peor fallo posible.
        """
        assert juez("apágate", "para") is False
        assert juez("para", "apágate") is False

    def test_sin_tabla_se_cae_a_la_comparacion_literal(self):
        """Más severa, nunca más laxa: el número saldrá bajo, no alto."""
        juez = medir_eco.juez_de_aciertos(None)
        assert juez("cancelar", "cancela") is False
        assert juez("cancela", "cancela") is True


class TestElUmbralEfectivo:
    """
    Si el número con el que se escucha no es el que el usuario puso, hay
    que decirlo: sin eso, dos mediciones "con umbral 600" pueden estar
    hechas con 180 y nadie se entera.
    """

    def test_se_avisa_de_que_la_calibracion_lo_piso(self):
        args = types.SimpleNamespace(umbral=None)
        config = ConfigFalsa(energy_threshold=600)
        assert "pisó" in medir_eco._origen_del_umbral(args, config, 180.0)

    def test_forzado_se_dice_forzado(self):
        args = types.SimpleNamespace(umbral=500)
        config = ConfigFalsa(energy_threshold=600)
        assert "forzado" in medir_eco._origen_del_umbral(args, config, 500.0)

    def test_automatico_cuando_no_se_pidio_nada(self):
        args = types.SimpleNamespace(umbral=None)
        config = ConfigFalsa(energy_threshold=0)
        assert medir_eco._origen_del_umbral(args, config, 412.0) == "automático"


class TestResumenesSinDatos:
    """Una medición cortada con Ctrl+C no puede reventar al resumir."""

    def test_falsos_vacio(self, capsys):
        assert medir_eco.resumen_falsos([]) is None
        assert "No se midió nada" in capsys.readouterr().out

    def test_interrupcion_vacia(self, capsys):
        assert medir_eco.resumen_interrupcion([]) is None
        assert "No se midió nada" in capsys.readouterr().out

    def test_una_sesion_limpia_da_cero(self, capsys):
        tramos = [{"frase": "x", "segundos": 30.0, "durante": [],
                   "despues": [], "se_corto_solo": False}]
        resumen = medir_eco.resumen_falsos(tramos)
        assert resumen["por_minuto"] == 0.0
        assert "Ni una" in capsys.readouterr().out


class TestElPuntoDeEntradaSeEjecuta:
    """
    La lección de comparar_stt: probar las piezas no prueba que el
    programa arranque. Esto recorre una medición entera con el motor y el
    micrófono fingidos.
    """

    def test_una_medicion_de_falsos_de_principio_a_fin(self, monkeypatch,
                                                       capsys):
        voz = VozFalsa()
        config = ConfigFalsa()

        # Se corta sola en cuanto empieza: no hay que esperar a una frase.
        def hablar(texto):
            voz.dichas.append(texto)

        voz.speak_blocking = hablar

        monkeypatch.setattr(medir_eco, "motor_real",
                            lambda args: (voz, config,
                                          medir_eco.igual_para_kalix))
        monkeypatch.setattr(medir_eco, "SEGUNDOS_DE_COLA", 0.05)
        monkeypatch.setattr("builtins.input", lambda *a: "")
        monkeypatch.setattr(sys, "argv",
                            ["medir_eco.py", "--falsos", "--frases", "2",
                             "--etiqueta", "auriculares"])

        assert medir_eco.main() == 0

        salida = capsys.readouterr().out
        assert len(voz.dichas) == 2
        assert "FC = 0.0 falsos comandos por minuto" in salida
        assert "| auriculares |" in salida       # la fila para el plan
        assert "etiqueta:      auriculares" in salida
        assert voz.apagado, "no se cerró el motor de voz al terminar"

    def test_sin_voz_habilitada_no_se_mide(self, monkeypatch, capsys):
        """
        Con System.voice_enabled en false, speak_blocking() no dice nada:
        la medición daría cero eco y sería mentira.
        """
        monkeypatch.setattr(medir_eco, "motor_real",
                            lambda args: (None, None, None))
        monkeypatch.setattr(sys, "argv", ["medir_eco.py", "--falsos"])
        assert medir_eco.main() == 1

    def test_cancelar_el_guion_no_encarga_otra_frase(self, monkeypatch):
        voz = VozFalsa()
        args = types.SimpleNamespace(frases=3, cancelado=True)
        monkeypatch.setattr("builtins.input", lambda *a: pytest.fail("No debe pedir Enter"))
        assert medir_eco.modo_falsos(args, voz, None, esperar_inicio=False) == []
        assert voz.dichas == []
