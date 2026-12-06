"""Contrasta VAD y ganancia en clips AEC locales; no cambia el producto."""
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
    parser.add_argument("--guardar", type=Path, required=True)
    args = parser.parse_args()
    if args.guardar.exists():
        parser.error("El informe ya existe")
    from faster_whisper import WhisperModel
    modelo = WhisperModel("small", device="cpu", compute_type="int8")
    informe = json.loads(args.informe.read_text(encoding="utf-8"))
    casos = []
    for registro in informe["audio_local"]:
        if registro["tipo"] != "microfono":
            continue
        audio = np.frombuffer(pcm(registro["archivo"]), dtype=np.int16).astype(np.float32)/32768.
        caso = {"archivo": registro["archivo"], "variantes": []}
        for vad, ganancia in ((False, 1), (True, 4), (False, 4)):
            segmentos, _ = modelo.transcribe(np.clip(audio*ganancia, -1, 1),
                language="es", task="transcribe", beam_size=VoiceEngine.WHISPER_BEAM,
                temperature=0., condition_on_previous_text=False, vad_filter=vad,
                vad_parameters=dict(min_silence_duration_ms=300, speech_pad_ms=250),
                no_speech_threshold=.6)
            resultado = {"vad": vad, "ganancia": ganancia,
                "texto": VoiceEngine.normalizar_transcripcion(" ".join(s.text for s in segmentos))}
            caso["variantes"].append(resultado)
        casos.append(caso)
        print(json.dumps(caso, ensure_ascii=False), flush=True)
    args.guardar.write_text(json.dumps({"validacion_acustica": False, "casos": casos},
        ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
