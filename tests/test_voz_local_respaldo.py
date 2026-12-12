import asyncio
import threading
from pathlib import Path

import pytest

from voice_engine import VoiceEngine
import voz_local


class ServicioRoto:
    async def stream(self):
        raise RuntimeError("HTTP 403")
        yield

    async def save(self, destino):
        raise RuntimeError("HTTP 403")


def preparar():
    voz = VoiceEngine.__new__(VoiceEngine)
    voz.voz_neuronal, voz.tts_rate, voz.tts_volume = "es-MX-DaliaNeural", 0, 0
    voz.avisos = []
    voz.aviso_de_voz = voz.avisos.append
    voz._nuevo_communicate = lambda *a, **k: ServicioRoto()
    return voz


def test_fallo_del_servicio_genera_archivo_para_la_misma_salida(monkeypatch, tmp_path):
    voz = preparar()
    ruta = tmp_path / "temporal.mp3"
    llamadas = []
    def generar(texto, destino, rate, volume):
        llamadas.append((texto, rate, volume))
        Path(destino).write_bytes(b"RIFF ejemplo")
        return "Voz española"
    monkeypatch.setattr(voz_local, "generar_audio_local", generar)
    assert asyncio.run(voz._generate_audio("hola", str(ruta))) == []
    assert llamadas == [("hola", 0, 0)] and ruta.read_bytes().startswith(b"RIFF")
    assert voz.voz_respaldo_activa and "voz local" in voz.avisos[0]
    assert voz.voz_neuronal == "es-MX-DaliaNeural"


def test_recuperacion_neuronal_retira_el_indicador_local(tmp_path):
    class ServicioSano:
        async def stream(self):
            yield {"type": "audio", "data": b"audio"}
    voz = preparar()
    voz.voz_respaldo_activa = True
    voz._nuevo_communicate = lambda *a, **k: ServicioSano()
    asyncio.run(voz._generate_audio("hola", str(tmp_path / "audio.mp3")))
    assert not voz.voz_respaldo_activa and not voz.avisos


def test_daniela_se_sintetiza_sin_pedir_voz_por_red(monkeypatch, tmp_path):
    voz = preparar()
    voz.voz_neuronal = voz_local.DANIELA
    voz.voz_respaldo_activa = True

    def generar(texto, destino, rate, volumen):
        Path(destino).write_text(f"{texto} {rate} {volumen}")

    def red(*_, **__):
        pytest.fail("La voz Daniela debe funcionar en local")

    monkeypatch.setattr(voz_local, "generar_daniela", generar)
    voz._nuevo_communicate = red
    ruta = tmp_path / "daniela.mp3"
    assert asyncio.run(voz._generate_audio("Hola", ruta)) == []
    assert ruta.read_text() == "Hola 0 0"
    assert not voz.voz_respaldo_activa


def test_tts_lento_pasa_a_local_y_evita_repetir_la_espera(monkeypatch, tmp_path):
    solicitudes = []

    class ServicioLento:
        async def stream(self):
            solicitudes.append("red")
            await asyncio.Event().wait()
            yield {"type": "audio", "data": b"audio"}

    def generar(texto, destino, *_):
        Path(destino).write_bytes(texto.encode())
        return "Voz española"

    monkeypatch.setattr(voz_local, "generar_audio_local", generar)
    voz = preparar()
    voz._nuevo_communicate = lambda *a, **kw: ServicioLento()
    voz.TTS_ESPERA_INICIAL = .01

    async def ejecutar():
        for texto in ("primera", "segunda"):
            ruta = tmp_path / f"{texto}.mp3"
            await asyncio.wait_for(voz._generate_audio(texto, ruta), timeout=1)
            assert ruta.read_text() == texto
        assert solicitudes == ["red"]
        assert voz.voz_respaldo_activa

    asyncio.run(ejecutar())


def test_cancelar_durante_generacion_local_no_deja_archivo(monkeypatch, tmp_path):
    inicio, liberar = threading.Event(), threading.Event()
    ruta = tmp_path / "cancelado.mp3"
    def generar(*args):
        inicio.set()
        assert liberar.wait(2)
        ruta.write_bytes(b"audio tardio")
        return "Voz española"
    monkeypatch.setattr(voz_local, "generar_audio_local", generar)
    async def ejecutar():
        voz = preparar()
        tarea = asyncio.create_task(voz._generate_audio("hola", str(ruta)))
        assert await asyncio.to_thread(inicio.wait, 2)
        tarea.cancel()
        liberar.set()
        with pytest.raises(asyncio.CancelledError):
            await tarea
        assert not ruta.exists() and not voz.avisos
    asyncio.run(ejecutar())


def test_un_fallo_del_respaldo_no_se_disfraza_de_exito(monkeypatch, tmp_path):
    def generar(*args):
        raise RuntimeError("No hay voz local en español")
    monkeypatch.setattr(voz_local, "generar_audio_local", generar)
    voz = preparar()
    with pytest.raises(RuntimeError, match="No hay voz local"):
        asyncio.run(voz._generate_audio("hola", str(tmp_path / "audio.mp3")))
    assert not voz.voz_respaldo_activa


def test_probar_voz_no_contamina_respaldo_ni_backoff(monkeypatch, tmp_path):
    import collections
    import types

    def generar_local(texto, destino, *_):
        Path(destino).write_bytes(b"RIFF prueba")
        return "Voz local"

    monkeypatch.setattr(voz_local, "generar_audio_local", generar_local)
    monkeypatch.setattr("voice_engine.data_path", lambda nombre: str(tmp_path / nombre))

    cargas = []
    musica = types.SimpleNamespace(
        load=lambda *args: cargas.append(args),
        play=lambda: None,
        get_busy=lambda: False,
        unload=lambda: None,
    )
    monkeypatch.setattr("voice_engine.pygame.mixer", types.SimpleNamespace(music=musica))

    voz = preparar()
    voz.voz_respaldo_activa = False
    voz._tts_reintentar_desde = 0.0
    voz._audio_lock = threading.Lock()
    voz._tts_state_lock = threading.Lock()
    voz._corte_id = 0
    voz._cerrado = False
    voz.habilitada = True
    voz.is_speaking = False
    voz.is_playing = False
    voz.palabras = []
    voz.speech_id = 0
    voz._dicho = collections.deque(maxlen=6)
    voz._tts_future = None
    voz._tts_loop = asyncio.new_event_loop()
    hilo_loop = threading.Thread(target=voz._ejecutar_loop_tts, daemon=True)
    hilo_loop.start()
    try:
        voz.probar_voz("hola", "es-MX-DaliaNeural", 0, 0)
        assert voz.voz_respaldo_activa is False
        assert voz._tts_reintentar_desde == 0.0
        assert voz.avisos == []
        assert cargas and cargas[0][1] == "wav"

        # Daniela en prueba tampoco altera un estado de respaldo activo.
        voz.voz_respaldo_activa = True
        monkeypatch.setattr(voz_local, "generar_daniela", lambda t, d, r, v: Path(d).write_bytes(b"RIFF daniela"))
        voz.probar_voz("hola", voz_local.DANIELA, 0, 0)
        assert voz.voz_respaldo_activa is True
    finally:
        voz._tts_loop.call_soon_threadsafe(voz._tts_loop.stop)
        hilo_loop.join(timeout=2)


def test_voz_local_tolera_velocidad_minima_y_atributos_sapi(monkeypatch, tmp_path):
    import sys
    import types

    assert voz_local._tiene_idioma_espanol("") is False
    assert voz_local._tiene_idioma_espanol("nohex;;409") is False
    assert voz_local._tiene_idioma_espanol(";40A;") is True
    assert voz_local._tiene_idioma_espanol("C0A") is True

    capturado = []

    class ConfigFalsa:
        def __init__(self, **kwargs):
            capturado.append(kwargs)

    class VozFalsa:
        def synthesize_wav(self, texto, audio, syn_config=None):
            audio.setnchannels(1)
            audio.setsampwidth(2)
            audio.setframerate(16000)
            audio.writeframes(b"\0\0")

    monkeypatch.setitem(sys.modules, "piper", types.ModuleType("piper"))
    monkeypatch.setitem(sys.modules, "piper.config", types.SimpleNamespace(SynthesisConfig=ConfigFalsa))
    monkeypatch.setattr(voz_local, "preparar_daniela", lambda: VozFalsa())

    destino = tmp_path / "daniela.wav"
    voz_local.generar_daniela("hola", destino, velocidad=-100, volumen=-200)
    assert destino.exists()
    assert capturado[0]["length_scale"] == pytest.approx(4.0)
    assert capturado[0]["volume"] == 0.0
