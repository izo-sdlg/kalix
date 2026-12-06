"""Regresiones P2 de audio/cámara/OCR con colaboradores ficticios, sin hardware."""
import asyncio
import sys
import threading
import time
import types
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
if "easyocr" not in sys.modules:
    doble = types.ModuleType("easyocr")
    doble.Reader = lambda *a, **k: None
    sys.modules["easyocr"] = doble

import voice_engine
import vision_engine
from gestos_camara import BucleDeGestos, manos_desde_resultado
from gestos_engine import InterpreteDeGestos, pellizco


def esperar(condicion, segundos=2):
    fin = time.monotonic() + segundos
    while time.monotonic() < fin:
        if condicion():
            return True
        time.sleep(0.005)
    return False


class MicroFalso:
    SAMPLE_RATE, SAMPLE_WIDTH, CHUNK = 48000, 2, 1024

    def __init__(self):
        self.stream = self
        self.entradas = 0
        self.nivel = lambda: 40
        self.estados = []
        self.voz = None

    def __enter__(self):
        self.entradas += 1
        return self

    def __exit__(self, *args):
        return False

    def read(self, cantidad):
        if self.voz is not None:
            self.estados.append(self.voz.is_playing)
        time.sleep(0.005)
        return np.full(cantidad, self.nivel(), dtype=np.int16).tobytes()


class MusicaFalsa:
    def __init__(self):
        self.reproducciones = 0
        self.ticks = 0

    def load(self, ruta):
        pass

    def play(self):
        self.reproducciones += 1

    def get_busy(self):
        return self.ticks > 0

    def stop(self):
        self.ticks = 0

    def unload(self):
        pass

    def tick(self, fps):
        time.sleep(0.005)
        self.ticks -= 1


@pytest.fixture
def voz(monkeypatch, tmp_path):
    micro, musica = MicroFalso(), MusicaFalsa()
    monkeypatch.setattr(voice_engine, "data_path", lambda nombre: str(tmp_path / nombre))
    monkeypatch.setattr(voice_engine.sr, "Microphone", lambda *a, **k: micro)
    monkeypatch.setattr(voice_engine.pygame, "mixer", types.SimpleNamespace(
        init=lambda: None, quit=lambda: None, music=musica))
    monkeypatch.setattr(voice_engine.pygame.time, "Clock", lambda: musica)
    motor = voice_engine.VoiceEngine()
    micro.voz = motor
    motor._micro_falso, motor._musica_falsa = micro, musica
    yield motor
    motor.shutdown()


@pytest.mark.parametrize("tasa", [16000, 44100, 48000])
def test_k44_palabra_clave_recibe_1280_muestras_reales_a_16khz(voz, tasa):
    recibido, lecturas = [], []

    class Fuente:
        SAMPLE_RATE, SAMPLE_WIDTH = tasa, 2

        def __init__(self):
            self.stream, self.posicion = self, 0

        def read(self, cantidad):
            lecturas.append(cantidad)
            t = np.arange(self.posicion, self.posicion + cantidad) / tasa
            self.posicion += cantidad
            return (np.sin(2 * np.pi * 1500 * t) * 12000).astype(np.int16).tobytes()

    def detectar(pcm):
        recibido.append(np.frombuffer(pcm, dtype=np.int16))
        return True

    voz.palabra_clave_activa = True
    voz._detector_palabra = types.SimpleNamespace(
        disponible=True, escuchar=detectar, reiniciar=lambda: None)

    assert voz._esperar_palabra_clave(Fuente())
    assert len(recibido[0]) == 1280
    frecuencias = np.fft.rfftfreq(1280, 1 / 16000)
    pico = frecuencias[np.argmax(np.abs(np.fft.rfft(recibido[0])))]
    assert pico == pytest.approx(1500, abs=12.5)
    assert lecturas[0] == round(1280 * tasa / 16000)


@pytest.mark.parametrize("accion", ["stop_audio", "shutdown"])
def test_k45_corte_y_apagado_cancelan_generacion_y_liberan_candado(voz, accion):
    iniciado, cancelado = threading.Event(), threading.Event()

    async def generar(*args, **kwargs):
        iniciado.set()
        try:
            await asyncio.Event().wait()
        finally:
            cancelado.set()

    voz._generate_audio = generar
    hablante = threading.Thread(target=voz.speak_blocking, args=("hola",))
    hablante.start()
    assert iniciado.wait(1)
    getattr(voz, accion)()
    hablante.join(timeout=1)

    assert not hablante.is_alive()
    assert cancelado.wait(1)
    assert not voz._audio_lock.locked()
    assert voz._musica_falsa.reproducciones == 0
    assert not voz.is_speaking and not voz.is_playing
    if accion == "shutdown":
        assert not voz._tts_loop_thread.is_alive()
        assert voz._tts_loop.is_closed()
        voz.speak_blocking("una frase posterior no puede reabrir el loop")


def test_k46_fallo_del_tts_no_calibra_el_ruido_como_eco(voz):
    async def fallar(*args, **kwargs):
        assert voz.is_speaking and not voz.is_playing
        raise RuntimeError("generación fallida")

    voz._generate_audio = fallar
    with pytest.raises(RuntimeError, match="no llegué a sonar"):
        voz.calibrar_contra_mi_voz("hola", segundos_de_ruido=0, espera_maxima=1)
    assert voz._micro_falso.estados == []


def test_apagado_con_ipc_cerrado_aun_borra_audio_temporal(voz, monkeypatch):
    iniciado = threading.Event()
    errores = []
    class SalidaCerrada:
        def stop(self): pass
        def unload(self): raise BrokenPipeError("IPC cerrado durante apagado")
        def close(self): pass
    voz.salida_audio = SalidaCerrada()
    async def generar(texto, archivo, **kwargs):
        Path(archivo).write_bytes(b"audio temporal")
        iniciado.set()
        await asyncio.Event().wait()
    voz._generate_audio = generar
    monkeypatch.setattr(threading, "excepthook", lambda args: errores.append(args.exc_value))
    hablante = threading.Thread(target=voz.speak_blocking, args=("hola",))
    hablante.start()
    assert iniciado.wait(1)
    voz.shutdown()
    hablante.join(timeout=2)
    assert not hablante.is_alive() and not errores
    assert not Path(voz.current_audio_file).exists()
    assert not voz._audio_lock.locked()


def test_k46_la_muestra_de_eco_solo_empieza_en_play(voz):
    generado, permitir = threading.Event(), threading.Event()

    async def generar(*args, **kwargs):
        generado.set()
        while not permitir.is_set():
            await asyncio.sleep(0.005)
        return []

    voz._generate_audio = generar
    voz._musica_falsa.ticks = 40
    voz._micro_falso.nivel = lambda: 600 if voz.is_playing else 40
    resultado = []
    calibrando = threading.Thread(target=lambda: resultado.append(
        voz.calibrar_contra_mi_voz("hola", segundos_de_ruido=0, espera_maxima=1)))
    calibrando.start()
    assert generado.wait(1)
    assert voz.is_speaking and not voz.is_playing
    assert voz._micro_falso.estados == []
    permitir.set()
    calibrando.join(timeout=2)
    assert not calibrando.is_alive()
    assert resultado[0]["eco"] == 600
    assert voz._micro_falso.estados
    assert all(voz._micro_falso.estados)


class Capturador:
    def __init__(self, tono=7, abierto=True):
        self.tono, self.abierto, self.liberado = tono, abierto, False

    def isOpened(self):
        return self.abierto

    def read(self):
        return True, np.full((8, 8, 3), self.tono, dtype=np.uint8)

    def release(self):
        self.liberado = True


def test_k47_alta_durante_join_reabre_solo_despues_de_release():
    dentro, soltar = threading.Event(), threading.Event()
    primero, segundo = Capturador(1), Capturador(2)

    def leer_bloqueado():
        dentro.set()
        assert soltar.wait(2)
        return True, np.ones((8, 8, 3), dtype=np.uint8)

    primero.read = leer_bloqueado
    aperturas = []

    def abrir():
        if aperturas:
            assert primero.liberado
        cap = primero if not aperturas else segundo
        aperturas.append(cap)
        return cap

    bus = vision_engine.CamaraCompartida(calentamiento=0, abrir=abrir)
    bus.suscribir("viejo")
    assert dentro.wait(1)
    baja = threading.Thread(target=bus.cancelar, args=("viejo",))
    baja.start()
    assert bus._parar.wait(1)
    bus.suscribir("nuevo")
    assert len(aperturas) == 1
    soltar.set()
    baja.join(timeout=2)
    try:
        assert esperar(lambda: len(aperturas) == 2)
        assert esperar(lambda: bus.ultimo_fotograma(espera=0.1) is not None)
        assert bus.suscriptores == ["nuevo"]
        assert np.all(bus.ultimo_fotograma() == 2)
    finally:
        bus.cancelar("nuevo")
    assert primero.liberado and segundo.liberado


class DetectorGestos:
    def __init__(self):
        self.cerrado = False

    def recognize_for_video(self, imagen, ms):
        return types.SimpleNamespace(hand_landmarks=[])

    def close(self):
        self.cerrado = True


def test_k48_no_anuncia_activacion_si_la_camara_no_abre():
    cap, detector = Capturador(abierto=False), DetectorGestos()
    bus = vision_engine.CamaraCompartida(calentamiento=0, abrir=lambda: cap)
    bucle = BucleDeGestos(bus, lambda i: None, crear_detector=lambda: detector)
    try:
        with pytest.raises(RuntimeError, match="No pude abrir la cámara"):
            bucle.arrancar(espera=1)
        assert esperar(lambda: not bucle.activo)
        assert bucle.error == bus.error
        assert detector.cerrado
        assert bus.suscriptores == []
    finally:
        bucle.parar()


def test_k48_espera_el_frame_y_propaga_perdida_durante_uso():
    class Bus:
        error = None
        imagen = None

        def suscribir(self, *args, **kwargs):
            pass

        def cancelar(self, *args):
            pass

        def ultimo_fotograma(self, **kwargs):
            return self.imagen

    bus, detector, avisos = Bus(), DetectorGestos(), []
    bucle = BucleDeGestos(bus, lambda i: None, fps=100, crear_detector=lambda: detector,
                          al_fallar=avisos.append)
    bucle._a_imagen = lambda marco: marco
    arrancado = threading.Event()
    inicio = threading.Thread(target=lambda: (bucle.arrancar(espera=1), arrancado.set()))
    inicio.start()
    assert esperar(lambda: bucle.activo)
    assert not bucle._resuelto.is_set()
    bus.imagen = np.zeros((480, 640, 3), dtype=np.uint8)
    assert arrancado.wait(1)
    bus.error = "La cámara dejó de dar fotogramas."
    assert esperar(lambda: not bucle.activo)
    assert bucle.error == bus.error
    assert avisos == [bus.error]
    assert detector.cerrado
    inicio.join(timeout=1)
    bucle.parar()


def test_k48_timeout_no_se_convierte_en_exito_ni_en_alta_tardia():
    dentro, soltar = threading.Event(), threading.Event()
    bus = types.SimpleNamespace(error=None, altas=[], bajas=[])
    bus.suscribir = lambda nombre, **kw: bus.altas.append(nombre)
    bus.cancelar = bus.bajas.append
    bus.ultimo_fotograma = lambda **kw: np.zeros((8, 8, 3), dtype=np.uint8)
    detectores = []

    def crear():
        detector = DetectorGestos()
        detectores.append(detector)
        dentro.set()
        assert soltar.wait(2)
        return detector

    bucle = BucleDeGestos(bus, lambda i: None, crear_detector=crear)
    bucle._a_imagen = lambda marco: marco
    try:
        with pytest.raises(RuntimeError, match="no estuvieron listos"):
            bucle.arrancar(espera=0.02)
        assert dentro.is_set()
        with pytest.raises(RuntimeError, match="no estuvieron listos"):
            bucle.arrancar(espera=0.02)
        assert len(detectores) == 1
        soltar.set()
        assert esperar(lambda: not bucle.activo)
        assert detectores[0].cerrado
        assert bus.altas == bus.bajas == []
        bucle.arrancar(espera=1)
        assert bus.altas == ["gestos"]
    finally:
        soltar.set()
        bucle.parar()
    assert bus.bajas == ["gestos"]


@pytest.mark.parametrize("tamano", [(640, 480), (480, 640), (1920, 1080)])
def test_k49_pellizco_respeta_geometria_de_calibracion_sin_clic_falso(tamano):
    ancho, alto = tamano
    pixeles = [(0, 0)] * 21
    pixeles[0], pixeles[5] = (100, 100), (100, 200)
    pixeles[4], pixeles[8] = (100, 150), (160, 150)
    puntos = [types.SimpleNamespace(x=x / ancho, y=y / alto) for x, y in pixeles]
    mano = manos_desde_resultado(types.SimpleNamespace(hand_landmarks=[puntos]), tamano)[0]
    assert mano.pellizco == pytest.approx(pellizco(pixeles))
    assert mano.pellizco == pytest.approx(0.60)
    assert "gesto_clic" not in InterpreteDeGestos().observar([mano], ahora=0)
    assert mano.muneca == pytest.approx((100 / ancho, 100 / alto))


def test_k50_guardar_durante_carga_publica_el_modelo_nuevo_sin_bloquear(voz, monkeypatch):
    dentro, soltar = threading.Event(), threading.Event()
    modelos = []

    def construir(nombre, **kwargs):
        modelos.append(nombre)
        if nombre == "small":
            dentro.set()
            assert soltar.wait(2)
        return types.SimpleNamespace(nombre=nombre)

    monkeypatch.setitem(sys.modules, "faster_whisper", types.SimpleNamespace(WhisperModel=construir))
    resultados = []
    carga = threading.Thread(target=lambda: resultados.append(voz._cargar_whisper()))
    carga.start()
    assert dentro.wait(1)
    preferencias = {("Voice", "whisper_modelo"): "medium"}
    config = types.SimpleNamespace(get=lambda seccion, clave, default=None:
                                   preferencias.get((seccion, clave), default))
    voz.aplicar_config(config)
    assert voz.whisper_modelo == "medium"
    assert carga.is_alive()  # Guardar ya terminó y la carga antigua sigue retenida
    soltar.set()
    carga.join(timeout=2)
    assert not carga.is_alive()
    assert modelos == ["small", "medium"]
    assert resultados[0].nombre == voz._cargar_whisper().nombre == "medium"


@pytest.fixture
def vision(monkeypatch, tmp_path):
    motor = vision_engine.VisionEngine.__new__(vision_engine.VisionEngine)
    motor._captura_local = threading.local()
    rutas = []
    original = motor._ruta_temporal

    def temporal(prefijo):
        ruta = original(prefijo)
        rutas.append(ruta)
        return ruta

    monkeypatch.setattr(motor, "_ruta_temporal", temporal)

    class Captura:
        monitors = [{"indice": 0}, {"indice": 1}, {"indice": 2}]

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def grab(self, region):
            nombre = str(region.get("indice", region.get("left", 0)))
            return types.SimpleNamespace(rgb=nombre.encode(), size=(1, 1))

    monkeypatch.setattr(vision_engine.mss, "mss", Captura)
    monkeypatch.setattr(vision_engine.mss.tools, "to_png",
                        lambda datos, tamano, output: Path(output).write_bytes(datos))
    yield motor, rutas
    for ruta in rutas:
        Path(ruta).unlink(missing_ok=True)


@pytest.mark.parametrize("region", [False, True])
def test_k51_lecturas_concurrentes_usan_capturas_propias_y_limpian(vision, region):
    motor, rutas = vision
    encontro = threading.Barrier(2)

    def leer(ruta, **kwargs):
        encontro.wait(timeout=2)
        return [Path(ruta).read_text()]

    motor._get_reader = lambda: types.SimpleNamespace(readtext=leer)
    resultados = {}

    def consultar(numero):
        resultados[numero] = (motor.read_region(numero, 0, 1, 1) if region
                              else motor.read_screen(numero))

    hilos = [threading.Thread(target=consultar, args=(i,)) for i in (1, 2)]
    for hilo in hilos:
        hilo.start()
    for hilo in hilos:
        hilo.join(timeout=2)
        assert not hilo.is_alive()
    assert resultados == {1: "1", 2: "2"}
    assert len(rutas) == len(set(rutas)) == 2
    assert all(not Path(ruta).exists() for ruta in rutas)


@pytest.mark.parametrize("lector_roto", [False, True])
@pytest.mark.parametrize("region", [False, True])
def test_k51_limpia_captura_en_error_ocr_o_lector_ausente(vision, lector_roto, region):
    motor, rutas = vision

    def leer(*args, **kwargs):
        raise RuntimeError("OCR falló")

    motor._get_reader = lambda: types.SimpleNamespace(readtext=leer) if lector_roto else None
    resultado = motor.read_region(1, 0, 1, 1) if region else motor.read_screen(1)
    assert resultado.startswith("Error:")
    assert all(not Path(ruta).exists() for ruta in rutas)


def test_k51_cleanup_historico_sin_ruta_solo_borra_captura_del_hilo(vision):
    motor, rutas = vision
    primera_limpia, segunda_lista = threading.Event(), threading.Event()
    observadas = {}

    def primera():
        observadas[1] = motor.capture_screen(1)
        assert segunda_lista.wait(1)
        motor.clean_vision()
        primera_limpia.set()

    def segunda():
        observadas[2] = motor.capture_screen(2)
        segunda_lista.set()
        assert primera_limpia.wait(1)
        observadas["segunda_intacta"] = Path(observadas[2]).exists()
        motor.clean_vision()

    hilos = [threading.Thread(target=primera), threading.Thread(target=segunda)]
    for hilo in hilos:
        hilo.start()
    for hilo in hilos:
        hilo.join(timeout=2)
        assert not hilo.is_alive()
    assert observadas["segunda_intacta"]
    assert all(not Path(ruta).exists() for ruta in rutas)


def test_k51_fallo_creando_temporal_no_borra_captura_anterior(vision, monkeypatch):
    motor, rutas = vision
    anterior = motor.capture_screen(1)

    def fallar(*args):
        raise OSError("sin espacio para otro temporal")

    monkeypatch.setattr(motor, "_ruta_temporal", fallar)
    assert motor.capture_screen(2) is None
    assert motor.capturar_region(1, 0, 1, 1) is None
    assert Path(anterior).read_text() == "1"
    motor.clean_vision()
    assert not Path(anterior).exists()


def test_k75_google_tiene_timeout_y_cancelar_descarta_captura(voz):
    assert 0 < voz.recognizer.operation_timeout <= 10
    voz.motor_stt = "google"
    voz.recognizer.recognize_google = lambda audio, language: "hola"
    assert voz._transcribir(object()) == "hola"

    def escuchar(*args, **kwargs):
        voz.cancelar_escucha()
        return types.SimpleNamespace(frame_data=b"\0\0", sample_width=2, sample_rate=16000)

    voz.recognizer.listen = escuchar
    voz._transcribir = lambda audio: pytest.fail("se transcribió después de cancelar")
    assert voz.listen(continuous=True) == ""
    assert voz.listen(continuous=True) == ""
    assert voz._micro_falso.entradas == 1


def test_k75_resultado_google_posterior_a_cancelar_no_se_entrega(voz):
    dentro, soltar = threading.Event(), threading.Event()
    voz.motor_stt = "google"
    voz.recognizer.listen = lambda *a, **k: types.SimpleNamespace(
        frame_data=b"\0\0", sample_width=2, sample_rate=16000)

    def reconocer(*args, **kwargs):
        dentro.set()
        assert soltar.wait(2)
        return "orden tardía"

    voz.recognizer.recognize_google = reconocer
    resultados = []
    escucha = threading.Thread(target=lambda: resultados.append(voz.listen(continuous=True)))
    escucha.start()
    assert dentro.wait(1)
    voz.cancelar_escucha()
    soltar.set()
    escucha.join(timeout=1)
    assert not escucha.is_alive()
    assert resultados == [""]


def test_k67_muestra_usa_opciones_locales_y_respeta_guardado_durante_generacion(voz):
    dentro, soltar = threading.Event(), threading.Event()
    recibido = []

    async def generar(texto, ruta, opciones_voz=None):
        recibido.append(opciones_voz)
        dentro.set()
        while not soltar.is_set():
            await asyncio.sleep(0.005)
        return []

    voz._generate_audio = generar
    voz.habilitada = False
    prueba = threading.Thread(target=voz.probar_voz, args=("hola", "prueba", 5, 7))
    prueba.start()
    assert dentro.wait(1)
    voz.voz_neuronal, voz.tts_rate, voz.tts_volume = "guardada", 30, 15
    soltar.set()
    prueba.join(timeout=1)
    assert not prueba.is_alive()
    assert recibido == [("prueba", 5, 7)]
    assert (voz.voz_neuronal, voz.tts_rate, voz.tts_volume, voz.habilitada) == (
        "guardada", 30, 15, False)

