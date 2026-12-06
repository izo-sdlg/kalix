"""Síntesis local a archivo, con Daniela y un respaldo de Windows."""
from functools import cache
import json
from pathlib import Path
from threading import Lock
import wave

from kalix_paths import project_root

DANIELA = "Daniela · Local"
_carga_daniela = Lock()


@cache
def _cargar_daniela():
    import onnxruntime
    from piper import PiperVoice
    from piper.config import PiperConfig

    modelo = project_root() / "modelos" / "voz-daniela" / "es_AR-daniela-high.onnx"
    with modelo.with_suffix(".onnx.json").open(encoding="utf-8") as archivo:
        config = PiperConfig.from_dict(json.load(archivo))
    opciones = onnxruntime.SessionOptions()
    opciones.intra_op_num_threads = 2
    opciones.inter_op_num_threads = 1
    sesion = onnxruntime.InferenceSession(
        str(modelo), sess_options=opciones, providers=["CPUExecutionProvider"])
    return PiperVoice(session=sesion, config=config)


def preparar_daniela():
    with _carga_daniela:
        return _cargar_daniela()


def generar_daniela(texto, destino, velocidad=0, volumen=0):
    from piper.config import SynthesisConfig

    voz = preparar_daniela()
    opciones = SynthesisConfig(
        length_scale=1 / (1 + velocidad / 100),
        volume=.85 * (1 + volumen / 100),
    )
    with wave.open(str(destino), "wb") as audio:
        voz.synthesize_wav(texto, audio, syn_config=opciones)


def generar_audio_local(texto, destino, velocidad=0, volumen=0):
    import pythoncom
    from win32com.client import Dispatch

    pythoncom.CoInitialize()
    voz = flujo = voces = token = elegida = None
    abierto = False
    try:
        voz = Dispatch("SAPI.SpVoice")
        voces = voz.GetVoices()
        for token in voces:
            idiomas = token.GetAttribute("Language").split(";")
            if any((int(idioma, 16) & 0x3ff) == 0x0a for idioma in idiomas):
                elegida = token
                break
        if elegida is None:
            raise RuntimeError("No hay una voz local en español instalada")
        nombre = elegida.GetDescription()
        voz.Voice = elegida
        voz.Rate = max(-10, min(10, round(int(velocidad) / 10)))
        voz.Volume = max(0, min(100, 100 + int(volumen)))
        flujo = Dispatch("SAPI.SpFileStream")
        # SAPI escribe WAVE; PyAV detecta el contenido del temporal .mp3.
        flujo.Open(str(Path(destino).resolve()), 3, False)
        abierto = True
        voz.AudioOutputStream = flujo
        voz.Speak(texto)
        return nombre
    finally:
        try:
            if abierto:
                flujo.Close()
        finally:
            voz = flujo = voces = token = elegida = None
            pythoncom.CoUninitialize()
