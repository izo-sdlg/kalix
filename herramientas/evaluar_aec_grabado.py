"""Laboratorio offline WebRTC: usa WAV/MP3 locales, nunca abre dispositivos.

La alineación usa los sellos ESTIMADOS de la sonda. Una reducción de energía
en este ensayo no aprueba interrupciones ni sustituye una integración duplex.
"""
import argparse
import json
from pathlib import Path
import sys
import wave

import av
import numpy as np

TASA = 16000


def decodificar(ruta):
    partes = []
    resampler = av.AudioResampler(format="s16", layout="mono", rate=TASA)
    with av.open(str(ruta)) as archivo:
        for frame in archivo.decode(audio=0):
            partes.extend(f.to_ndarray().reshape(-1) for f in resampler.resample(frame))
        partes.extend(f.to_ndarray().reshape(-1) for f in resampler.resample(None))
    return np.concatenate(partes).astype(np.int16) if partes else np.zeros(0, dtype=np.int16)


def referencia_del_tramo(inicio, cantidad, reproducciones):
    salida = np.zeros(cantidad, dtype=np.float32)
    for reproduccion, muestras in reproducciones:
        # Solo las muestras que llegaron a reproducción, nunca la cola
        # generada que el corte dejó sin sonar.
        largo = min(len(muestras), round(reproduccion["segundos"] * TASA))
        desplazamiento = round((reproduccion["desde"] - inicio) * TASA)
        destino = max(0, desplazamiento)
        origen = max(0, -desplazamiento)
        n = min(cantidad - destino, largo - origen)
        if n > 0:
            salida[destino:destino+n] += muestras[origen:origen+n]
    return np.clip(salida, -32768, 32767).astype(np.int16)


def rms(muestras):
    return float(np.sqrt(np.mean(muestras.astype(np.float64) ** 2))) if len(muestras) else 0.


def guardar_wav(ruta, muestras):
    with wave.open(str(ruta), "wb") as archivo:
        archivo.setnchannels(1)
        archivo.setsampwidth(2)
        archivo.setframerate(TASA)
        archivo.writeframes(muestras.astype("<i2").tobytes())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("informe", type=Path)
    parser.add_argument("--biblioteca", type=Path, required=True,
                        help="Carpeta aislada con pywebrtc_audio")
    parser.add_argument("--salida", type=Path, required=True)
    parser.add_argument("--transcribir", action="store_true")
    args = parser.parse_args()
    if args.salida.exists():
        parser.error("La salida ya existe; elige una carpeta nueva")
    sys.path.insert(0, str(args.biblioteca.resolve()))
    from pywebrtc_audio import EchoCanceller
    informe = json.loads(args.informe.read_text(encoding="utf-8"))
    if informe.get("audio_microfono", "crudo") != "crudo":
        parser.error("La captura ya tiene AEC; no aplicar cancelación dos veces")
    referencias = [r for r in informe["audio_local"] if r["tipo"] == "tts_generado"]
    if len(referencias) != len(informe["reproducciones"]):
        parser.error("No se puede asociar inequívocamente generación y reproducción")
    reproducciones = [(r, decodificar(ref["archivo"]))
                      for r, ref in zip(informe["reproducciones"], referencias)]
    args.salida.mkdir(parents=True)
    modelo = None
    if args.transcribir:
        from faster_whisper import WhisperModel
        modelo = WhisperModel("small", device="cpu", compute_type="int8")
    resultados = []
    for registro in informe["audio_local"]:
        if registro["tipo"] != "microfono":
            continue
        near = decodificar(registro["archivo"])
        far = referencia_del_tramo(registro["desde_estimado"], len(near), reproducciones)
        if not np.any(far):
            continue
        aec = EchoCanceller(sample_rate=TASA, num_channels=1, stream_delay_ms=0)
        residual = aec.process(near, far)
        ruta = args.salida / Path(registro["archivo"]).name
        guardar_wav(ruta, residual)
        antes, despues = rms(near), rms(residual)
        resultado = {"captura": registro["archivo"], "residual": str(ruta.resolve()),
                     "rms_antes": antes, "rms_despues": despues,
                     "reduccion_db": float(20*np.log10(max(antes, 1e-9)/max(despues, 1e-9))),
                     "alineacion": "sellos_estimados_sin_calibrar", "aec_reiniciado_por_clip": True}
        if modelo is not None:
            for nombre, datos in (("texto_crudo", near), ("texto_residual", residual)):
                segmentos, _ = modelo.transcribe(datos.astype(np.float32)/32768., language="es",
                                                 beam_size=5, vad_filter=True)
                resultado[nombre] = " ".join(s.text.strip() for s in segmentos)
        resultados.append(resultado)
        print(json.dumps(resultado, ensure_ascii=False), flush=True)
    (args.salida / "informe.json").write_text(json.dumps(
        {"producto_validado": False, "informe_origen": str(args.informe),
         "casos": resultados}, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
