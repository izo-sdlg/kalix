"""Compara las mismas muestras crudas/residuales, sin captura ni reproducción."""
import argparse
import json
from pathlib import Path
import sys
import wave

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from voice_engine import VoiceEngine


def pcm(ruta):
    with wave.open(str(ruta), "rb") as archivo:
        if (archivo.getnchannels(), archivo.getsampwidth(), archivo.getframerate()) != (1, 2, 16000):
            raise ValueError("Se necesita PCM mono 16 bit a 16 kHz")
        return archivo.readframes(archivo.getnframes())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("informe", type=Path)
    parser.add_argument("--guardar", type=Path, required=True)
    args = parser.parse_args()
    if args.guardar.exists():
        parser.error("El informe ya existe; elige otro nombre")
    informe = json.loads(args.informe.read_text(encoding="utf-8"))
    archivos = informe["aec"]["archivos_continuos"]
    crudo = pcm(next(p for p in archivos if p.endswith("duplex_microfono_crudo.wav")))
    residual = pcm(next(p for p in archivos if p.endswith("duplex_residual_aec.wav")))
    if len(crudo) != len(residual):
        parser.error("Los streams no tienen la misma longitud")
    from faster_whisper import WhisperModel
    modelo = WhisperModel("small", device="cpu", compute_type="int8")
    voz = VoiceEngine.__new__(VoiceEngine)
    casos = []
    for registro in informe["audio_local"]:
        if registro["tipo"] != "microfono":
            continue
        clip = pcm(registro["archivo"])
        inicio = residual.find(clip)
        if inicio < 0 or inicio % 2:
            raise ValueError(f"Clip no localizable exactamente: {registro['archivo']}")
        caso = {"captura": registro["archivo"], "muestra_inicial": inicio//2,
                "segundos": len(clip)/32000., "alineacion": "muestras_identicas"}
        for nombre, datos in (("texto_crudo", crudo[inicio:inicio+len(clip)]),
                              ("texto_residual", clip)):
            muestras = np.frombuffer(datos, dtype=np.int16).astype(np.float32)/32768.
            caso[nombre] = voz._pasada_whisper(modelo, muestras)
        casos.append(caso)
        print(json.dumps(caso, ensure_ascii=False), flush=True)
    args.guardar.write_text(json.dumps({"producto_validado": False,
                                       "casos": casos}, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
