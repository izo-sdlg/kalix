"""Pruebas unitarias del evaluador multi-modelo STT (sin micrófono ni descarga)."""
import sys
import threading
import types
from unittest.mock import Mock

import speech_recognition as sr

from herramientas import evaluar_stt_completo as bench


def test_bateria_casos_se_resuelve_exactamente_contra_despachador_actual():
    esqueleto = bench.esqueleto_del_nucleo()
    assert esqueleto is not None
    for caso in bench.BATERIA_CASOS:
        intencion, arg = bench.resolver_intencion_real(esqueleto, caso.texto)
        assert intencion == caso.intencion_esperada, (
            f"Caso {caso.id} ('{caso.texto}'): dio {intencion}, esperaba {caso.intencion_esperada}"
        )
        if caso.arg_spotify:
            assert arg == caso.arg_spotify


def test_parsear_perfil_y_similitud_palabras():
    perfil = bench.parsear_perfil("large-v3-turbo:1:8")
    assert perfil.modelo == "large-v3-turbo"
    assert perfil.beam_size == 1
    assert perfil.hilos == 8

    assert bench.similitud_palabras("qué hora es", "Que hora es?") == 1.0
    assert bench.similitud_palabras("pon Bohemian Rhapsody en Spotify", "pon Bohemian en Spotify") == 0.8
    assert bench.similitud_palabras("hola mundo", "") == 0.0


def test_guardar_y_cargar_wav_y_evaluar_perfil_simulado(tmp_path, monkeypatch):
    audio = sr.AudioData(b"\x00\x01" * 1600, 16000, 2)
    caso = bench.BATERIA_CASOS[6]  # spotify Bad Bunny
    bench.guardar_audio_wav(audio, tmp_path / f"{caso.id}.wav")
    cargado = bench.cargar_audio_wav(tmp_path / f"{caso.id}.wav")
    assert cargado.sample_rate == 16000
    assert cargado.sample_width == 2

    motor_falso = Mock()
    motor_falso._cargar_whisper.return_value = object()

    def transcribir(aud):
        aud._kalix_texto_primario = "reproduzco una canción de Bad Bunny en Spotify"
        return "reproduzco una canción de Bad Bunny en Spotify"

    motor_falso._transcribir_con_whisper.side_effect = transcribir
    monkeypatch.setattr(bench, "motor_hueco", lambda *a, **k: motor_falso)

    esqueleto = bench.esqueleto_del_nucleo()
    perfil = bench.PerfilSTT("small test", "small", 5, 8)
    bloque = bench.evaluar_perfil(perfil, tmp_path, [caso], esqueleto)

    assert bloque["aciertos"] == 1
    assert bloque["total"] == 1
    assert motor_falso.WHISPER_BEAM == 5
    assert motor_falso.whisper_hilos == 8

    md = bench.formatear_resumen_md({
        "fecha": "2026-12-06",
        "audios_evaluados": 1,
        "perfiles": [bloque],
    })
    assert "small test" in md
    assert "1/1 (100%)" in md


def test_voice_engine_pasa_cpu_threads_si_whisper_hilos_positivo(monkeypatch):
    from voice_engine import VoiceEngine

    llamadas = []

    def construir(modelo, **kwargs):
        llamadas.append((modelo, kwargs))
        return object()

    monkeypatch.setitem(sys.modules, "faster_whisper", types.SimpleNamespace(WhisperModel=construir))

    voz = VoiceEngine.__new__(VoiceEngine)
    voz.whisper_modelo = "small"
    voz.whisper_computo = "int8"
    voz.whisper_hilos = 8
    voz._whisper = None
    voz._whisper_lock = threading.Lock()
    voz._whisper_config_lock = threading.Lock()
    voz._whisper_generacion = 0
    voz._whisper_roto = False

    assert voz._cargar_whisper() is not None
    assert llamadas == [("small", {"device": "cpu", "compute_type": "int8", "cpu_threads": 8})]
