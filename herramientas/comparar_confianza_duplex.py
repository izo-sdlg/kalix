"""Confianza de las mismas capturas crudas/residuales; diagnóstico offline."""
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
    parser.add_argument("informes", nargs="+", type=Path)
    parser.add_argument("--guardar", type=Path, required=True)
    args = parser.parse_args()
    if args.guardar.exists():
        parser.error("El informe ya existe")
    from faster_whisper import WhisperModel
    modelo = WhisperModel("small", device="cpu", compute_type="int8")
    casos = []
    for ruta in args.informes:
        informe = json.loads(ruta.read_text(encoding="utf-8"))
        archivos = informe["aec"]["archivos_continuos"]
        crudo = pcm(next(p for p in archivos if p.endswith("duplex_microfono_crudo.wav")))
        residual = pcm(next(p for p in archivos if p.endswith("duplex_residual_aec.wav")))
        if len(crudo) != len(residual):
            raise ValueError("Streams de distinta longitud")
        for registro in informe["audio_local"]:
            if registro["tipo"] != "microfono":
                continue
            clip = pcm(registro["archivo"])
            inicio = residual.find(clip)
            if inicio < 0 or inicio % 2:
                raise ValueError("Clip no alineable")
            caso = {"informe": str(ruta), "archivo": registro["archivo"]}
            for nombre, datos in (("crudo", crudo[inicio:inicio+len(clip)]), ("residual", clip)):
                audio = np.frombuffer(datos, dtype=np.int16).astype(np.float32)/32768.
                segmentos, _ = modelo.transcribe(audio, language="es", task="transcribe",
                    beam_size=VoiceEngine.WHISPER_BEAM, temperature=0.,
                    condition_on_previous_text=False, vad_filter=True,
                    vad_parameters=dict(min_silence_duration_ms=300, speech_pad_ms=250),
                    no_speech_threshold=.6)
                segmentos = list(segmentos)
                pesos = [max(1, len(s.tokens)) for s in segmentos]
                caso[nombre] = {"texto": VoiceEngine.normalizar_transcripcion(" ".join(s.text for s in segmentos)),
                    "logprob": sum(s.avg_logprob*p for s,p in zip(segmentos,pesos))/sum(pesos) if pesos else None,
                    "no_habla": max((s.no_speech_prob for s in segmentos), default=None)}
            casos.append(caso)
            print(json.dumps(caso, ensure_ascii=False), flush=True)
    args.guardar.write_text(json.dumps({"validacion_acustica": False, "casos": casos},
        ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
