"""Reprocesa streams continuos crudos; diagnóstico local, sin dispositivos."""
import argparse
import json
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from herramientas.comparar_voz_duplex import pcm
from voice_engine import VoiceEngine


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("informe", type=Path)
    parser.add_argument("--biblioteca", type=Path, required=True)
    parser.add_argument("--guardar", type=Path, required=True)
    args = parser.parse_args()
    if args.guardar.exists():
        parser.error("El informe ya existe")
    sys.path.insert(0, str(args.biblioteca.resolve()))
    from pywebrtc_audio import EchoCanceller
    from faster_whisper import WhisperModel
    informe = json.loads(args.informe.read_text(encoding="utf-8"))
    archivos = informe["aec"]["archivos_continuos"]
    def stream(nombre):
        return pcm(next(p for p in archivos if p.endswith(nombre + ".wav")))
    crudo = stream("duplex_microfono_crudo")
    referencia = stream("duplex_referencia_salida")
    residual = stream("duplex_residual_aec")
    if not len(crudo) == len(referencia) == len(residual):
        raise ValueError("Streams de distinta longitud")
    clips = []
    for registro in informe["audio_local"]:
        if registro["tipo"] == "microfono":
            clip = pcm(registro["archivo"])
            inicio = residual.find(clip)
            if inicio < 0 or inicio % 2:
                raise ValueError("Clip no alineable exactamente")
            clips.append((registro["archivo"], inicio//2, len(clip)//2))
    near = np.frombuffer(crudo, dtype=np.int16)
    far = np.frombuffer(referencia, dtype=np.int16)
    modelo = WhisperModel("small", device="cpu", compute_type="int8")
    voz = VoiceEngine.__new__(VoiceEngine)
    resultados = []
    for retardo in (0, 20, 60, 120):
        aec = EchoCanceller(sample_rate=16000, num_channels=1, stream_delay_ms=retardo)
        limpio = np.empty_like(near)
        for inicio in range(0, len(near), 320):
            fin = min(inicio + 320, len(near))
            limpio[inicio:fin] = aec.process(near[inicio:fin].copy(), far[inicio:fin].copy())
        casos = []
        for archivo, inicio, largo in clips:
            muestra = limpio[inicio:inicio+largo].astype(np.float32)/32768.
            caso = {"archivo": archivo, "texto": voz._pasada_whisper(modelo, muestra)}
            casos.append(caso)
            print(json.dumps({"retardo_ms": retardo, **caso}, ensure_ascii=False), flush=True)
        resultados.append({"retardo_ms": retardo, "casos": casos})
    args.guardar.write_text(json.dumps({"validacion_acustica": False,
        "estado_continuo_desde_inicio": True, "resultados": resultados},
        ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
