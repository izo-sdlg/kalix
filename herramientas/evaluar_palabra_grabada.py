"""Reproduce WAV locales en el detector real, sin micrófono ni acciones."""
import argparse
import json
from pathlib import Path
import sys
import wave

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from wake_word import DetectorPalabraClave, MUESTRAS_POR_FOTOGRAMA


def evaluar(ruta):
    with wave.open(str(ruta), "rb") as wav:
        if (wav.getnchannels(), wav.getsampwidth(), wav.getframerate()) != (1, 2, 16000):
            raise ValueError("Se requiere PCM mono int16 a 16000 Hz")
        pcm = np.frombuffer(wav.readframes(wav.getnframes()), dtype=np.int16)
    detector = DetectorPalabraClave()
    modelo = detector.cargar()
    if modelo is None:
        raise RuntimeError("Detector no disponible")
    puntuaciones = []
    for inicio in range(0, len(pcm)-MUESTRAS_POR_FOTOGRAMA+1, MUESTRAS_POR_FOTOGRAMA):
        reconocido = detector.escuchar(pcm[inicio:inicio+MUESTRAS_POR_FOTOGRAMA])
        # openWakeWord conserva la predicción ANTES del filtro VAD.
        sin_vad = max((float(buffer[-1]) for buffer in modelo.prediction_buffer.values()
                       if buffer), default=0.)
        puntuaciones.append({"segundo": (inicio+MUESTRAS_POR_FOTOGRAMA)/16000,
            "con_vad": float(detector.ultima_puntuacion), "sin_vad": sin_vad,
            "reconocido": bool(reconocido)})
    return {"archivo": str(ruta.resolve()), "duracion": len(pcm)/16000,
        "maximo_con_vad": max((p["con_vad"] for p in puntuaciones), default=0.),
        "maximo_sin_vad": max((p["sin_vad"] for p in puntuaciones), default=0.),
        "activaciones": [p for p in puntuaciones if p["reconocido"]],
        "puntuaciones": puntuaciones}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--entrada", type=Path, action="append", required=True)
    parser.add_argument("--guardar", type=Path, required=True)
    args = parser.parse_args()
    informes = [evaluar(ruta) for ruta in args.entrada]
    args.guardar.parent.mkdir(parents=True, exist_ok=True)
    with args.guardar.open("x", encoding="utf-8") as salida:
        json.dump(informes, salida, ensure_ascii=False, indent=2)
    for informe in informes:
        print(json.dumps({k: v for k, v in informe.items() if k != "puntuaciones"},
                         ensure_ascii=False))


if __name__ == "__main__":
    main()
