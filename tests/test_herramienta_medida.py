"""
Tests de la herramienta de medida (herramientas/comparar_stt.py).

Por qué una herramienta interna merece tests
--------------------------------------------
Porque ya falló, y falló del peor modo posible: en silencio y gastando el
tiempo del usuario.

`motor_hueco()` construye un VoiceEngine con `__new__` para no abrir
altavoces ni hilos. Al añadir la segunda pasada, VoiceEngine ganó dos
atributos nuevos en `__init__`... que ese objeto no ejecuta. La
transcripción reventaba con un AttributeError, el `except` amplio lo
convertía en "(falló)", y la herramienta imprimió una tabla con 0/23
perfectamente formateada, como si fuera un resultado.

Una medición equivocada es peor que ninguna. Estos tests fijan que la
herramienta pueda transcribir de verdad y que mida LO MISMO que KALIX.
"""
import sys
import types
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "herramientas"))

import comparar_stt  # noqa: E402
from voice_engine import VoiceEngine  # noqa: E402


class AudioFalso:
    def get_raw_data(self, convert_rate=None, convert_width=None):
        return b"\0\0" * 1600


class TestElMotorHuecoEstaCompleto:
    """
    El fallo real: al objeto le faltaban atributos y nadie se enteró hasta
    que el usuario perdió tres minutos hablándole.
    """

    def test_tiene_todo_lo_que_toca_transcribir(self, monkeypatch):
        """
        Se transcribe de verdad, con el modelo simulado. Si a VoiceEngine
        le sale un atributo nuevo que motor_hueco no rellena, esto falla
        aquí y no en mitad de una medición.
        """
        motor = comparar_stt.motor_hueco("small", "int8",
                                         con_segunda_pasada=False)
        monkeypatch.setattr(motor, "_cargar_whisper", lambda: object())
        monkeypatch.setattr(motor, "_pasada_whisper",
                            lambda modelo, muestras, hotwords=None: "cancelar")

        assert motor._transcribir_con_whisper(AudioFalso()) == "cancelar"

    def test_los_atributos_de_la_segunda_pasada_existen_siempre(self):
        """
        Van declarados en la CLASE justo para esto: da igual cómo se
        construya el objeto, existen.
        """
        crudo = VoiceEngine.__new__(VoiceEngine)
        assert crudo.comprobar_orden is None
        assert crudo.hotwords_ordenes == ""

    def test_sin_segunda_pasada_no_revienta(self, monkeypatch):
        motor = comparar_stt.motor_hueco("small", "int8",
                                         con_segunda_pasada=False)
        monkeypatch.setattr(motor, "_cargar_whisper", lambda: object())
        monkeypatch.setattr(motor, "_pasada_whisper",
                            lambda m, s, hotwords=None: "algo raro")
        assert motor._transcribir_con_whisper(AudioFalso()) == "algo raro"


class TestPiezasDelNucleo:
    """
    La herramienta tiene que medir CON la segunda pasada: sin ella el
    número sale más bajo que lo que hace KALIX de verdad.
    """

    def test_devuelve_un_resolutor_que_funciona(self):
        comprobar, vocabulario = comparar_stt.piezas_del_nucleo()
        assert comprobar is not None, "sin resolutor no hay segunda pasada"
        assert comprobar("cancelar")
        assert comprobar("apagate")
        assert not comprobar("Ganza la")

    def test_devuelve_vocabulario_con_las_criticas(self):
        _, vocabulario = comparar_stt.piezas_del_nucleo()
        for palabra in ["cancelar", "apagate", "confirmar", "cállate"]:
            assert palabra in vocabulario

    def test_no_arranca_camara_ni_base_de_datos(self):
        """
        Se construye con __new__ a propósito: NeuralThread() abriría la
        cámara, ChromaDB y las credenciales de Google solo para leer una
        tabla de frases.

        Se mira __dict__ y no hasattr: sobre un QObject al que no se le
        llamó __init__, cualquier atributo que falte lanza RuntimeError en
        vez de devolver False, y hasattr no lo atrapa.
        """
        comprobar, _ = comparar_stt.piezas_del_nucleo()
        montado = set(comprobar.__self__.__dict__)

        assert montado == {"simplificador", "registro"}, (
            f"se construyó de más: {montado}")

    def test_si_falla_avisa_en_vez_de_reventar(self, monkeypatch):
        """
        Sin las piezas la herramienta debe seguir midiendo, diciendo que va
        sin segunda pasada. Quedarse sin medición por esto sería peor.
        """
        import builtins
        original = builtins.__import__

        def importar(nombre, *a, **kw):
            if nombre == "kalix_neural":
                raise ImportError("simulado")
            return original(nombre, *a, **kw)

        monkeypatch.setattr(builtins, "__import__", importar)
        comprobar, vocabulario = comparar_stt.piezas_del_nucleo()
        assert comprobar is None
        assert vocabulario == ""


class TestComparacionDeResultados:
    @pytest.mark.parametrize("oido,esperado,vale", [
        ("apagate", "apágate", True),      # solo la tilde: KALIX ya lo acepta
        ("Apágate", "apágate", True),
        ("aparate", "apágate", False),
        ("cállate", "cállate", True),
        ("gracias", "cállate", False),
        ("", "cancelar", False),
        (None, "cancelar", False),
    ])
    def test_lo_que_cuenta_como_acierto(self, oido, esperado, vale):
        assert comparar_stt.igual_para_kalix(oido, esperado) is vale


class TestElMicrofonoSeMontaComoKalix:
    def test_un_umbral_forzado_desactiva_el_ajuste_dinamico(self,
                                                            monkeypatch):
        """
        Igual que hace VoiceEngine.aplicar_config: con umbral manual, el
        ajuste dinámico tiene que apagarse o lo pisa.
        """
        creados = {}

        class MicroFalso:
            def __init__(self, device_index=None):
                creados["indice"] = device_index

        monkeypatch.setattr(comparar_stt.sr, "Microphone", MicroFalso)

        reconocedor, _ = comparar_stt.preparar_microfono(umbral_forzado=500)
        assert reconocedor.energy_threshold == 500
        assert reconocedor.dynamic_energy_threshold is False


class TestElPuntoDeEntradaSeEjecuta:
    """
    La lección de la segunda vez que falló.

    Los tests de arriba prueban las piezas -motor_hueco, piezas_del_nucleo,
    igual_para_kalix- y todas pasaban mientras `main()` reventaba con un
    TypeError en la primera línea, porque una refactorización dejó
    `modo_ordenes(args)` recibiendo dos argumentos.

    Probar las piezas no prueba que el programa arranque. Esto sí: recorre
    la ruta completa con el micrófono y el modelo fingidos.
    """

    def test_una_medicion_entera_de_principio_a_fin(self, monkeypatch, capsys):
        turnos = []

        class AudioDeTurno:
            def __init__(self, orden):
                self.orden = orden

            def get_raw_data(self, convert_rate=None, convert_width=None):
                return b"\0\0" * 1600

        # El micrófono devuelve, en orden, un audio por cada orden pedida.
        pendientes = list(comparar_stt.ORDENES_CRITICAS)

        def grabar_falso(reconocedor, microfono, segundos=6):
            return AudioDeTurno(pendientes.pop(0)) if pendientes else None

        monkeypatch.setattr(comparar_stt, "grabar", grabar_falso)
        monkeypatch.setattr(comparar_stt, "preparar_microfono",
                            lambda umbral=None: (None, None))

        def transcribir_falso(motor, audio):
            turnos.append(audio.orden)
            return audio.orden, 900.0   # siempre acierta

        monkeypatch.setattr(comparar_stt, "transcribir_whisper",
                            transcribir_falso)
        monkeypatch.setattr(comparar_stt, "motor_hueco",
                            lambda *a, **k: types.SimpleNamespace(
                                _cargar_whisper=lambda: None,
                                comprobar_orden=lambda t: True,
                                hotwords_ordenes="cancelar apagate"))
        monkeypatch.setattr(sys, "argv",
                            ["comparar_stt.py", "--ordenes",
                             "--repeticiones", "1", "--umbral", "500"])

        comparar_stt.main()

        salida = capsys.readouterr().out
        assert turnos == comparar_stt.ORDENES_CRITICAS
        assert "UMBRAL: 500 (forzado)" in salida
        assert f"{len(comparar_stt.ORDENES_CRITICAS)}" in salida
        assert "100%" in salida


class TestResumenSinDatos:
    def test_una_medicion_vacia_no_revienta(self, capsys):
        args = types.SimpleNamespace(modelo="small", computo="int8",
                                     umbral=None)
        comparar_stt.resumen_ordenes({}, [], args)
        assert "No se midió nada" in capsys.readouterr().out
