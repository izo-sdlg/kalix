"""Reproducción local con Whisper: sin micrófono, cámara ni acciones externas.

La síntesis opcional usa las voces instaladas de Windows y escribe WAV,
sin reproducirlos. No sustituye una validación con la voz del usuario.
"""
import argparse
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def sintetizar(carpeta):
    import win32com.client
    carpeta.mkdir(parents=True, exist_ok=False)
    voz = win32com.client.Dispatch("SAPI.SpVoice")
    voces = voz.GetVoices()
    frases = [
        ("Hey Kalix", True), ("Hey Kalix, qué hora es", True),
        ("Hey Kalix, para", True), ("Hey Jarvis", False),
        ("Escribe Hey Kalix en el documento", False),
        ("Qué hora es", False), ("Hey Carlos", False),
    ]
    entradas = []
    for indice in range(voces.Count):
        token = voces.Item(indice)
        voz.Voice = token
        for numero, (frase, esperado) in enumerate(frases):
            ruta = carpeta / f"voz_{indice}_{numero}.wav"
            salida = win32com.client.Dispatch("SAPI.SpFileStream")
            salida.Format.Type = 18  # SAFT16kHz16BitMono
            salida.Open(str(ruta.resolve()), 3)  # SSFMCreateForWrite
            try:
                voz.AudioOutputStream = salida
                voz.Speak(frase)
            finally:
                salida.Close()
            entradas.append((ruta, esperado, frase, token.GetDescription()))
    return entradas


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--entrada", type=Path, action="append", default=[])
    parser.add_argument("--reproducir-informe", type=Path,
                        help="Conserva etiquetas y reproduce el audio de un informe anterior")
    parser.add_argument("--sintesis-windows", type=Path, help="Carpeta NUEVA de muestras")
    parser.add_argument("--guardar", type=Path, required=True)
    args = parser.parse_args()
    if args.guardar.exists():
        parser.error("El informe ya existe")
    if not args.entrada and args.sintesis_windows is None and args.reproducir_informe is None:
        parser.error("Falta audio para reproducir")
    import numpy as np
    import speech_recognition as sr
    from faster_whisper import WhisperModel
    from voice_engine import VoiceEngine
    from wake_word import separar_llamada_kalix
    entradas = [(p, False, None, None) for p in args.entrada]
    if args.reproducir_informe is not None:
        anterior = json.loads(args.reproducir_informe.read_text(encoding="utf-8"))
        entradas += [(Path(r["audio"]), r["esperado"], r["frase"], r["voz"])
                     for r in anterior["resultados"]]
    if args.sintesis_windows is not None:
        entradas += sintetizar(args.sintesis_windows)
    # Solo caché local: no descargar otro modelo ni recurrir a Google.
    modelo = WhisperModel("small", device="cpu", compute_type="int8", local_files_only=True)
    motor = VoiceEngine.__new__(VoiceEngine)
    resultados = []
    for ruta, esperado, frase, voz in entradas:
        with sr.AudioFile(str(ruta)) as fuente:
            audio = sr.Recognizer().record(fuente)
        pcm = audio.get_raw_data(convert_rate=16000, convert_width=2)
        muestras = np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0
        inicio = time.monotonic()
        texto = motor._pasada_whisper(modelo, muestras)
        llamada, orden = separar_llamada_kalix(texto)
        registro = {"audio": str(ruta.resolve()), "sintetica": frase is not None,
            "frase": frase, "voz": voz, "esperado": esperado,
            "texto": str(texto), "llamada": llamada, "orden": orden,
            "transcripcion_segundos": time.monotonic()-inicio,
            "duracion_segundos": len(muestras)/16000, "acierto": llamada == esperado}
        resultados.append(registro)
        print(json.dumps(registro, ensure_ascii=False), flush=True)
    informe = {"prueba_fisica": False, "modelo": "small", "hotwords": False,
        "audio_enviado": False, "resultados": resultados,
        "aciertos": sum(r["acierto"] for r in resultados), "total": len(resultados)}
    args.guardar.parent.mkdir(parents=True, exist_ok=True)
    with args.guardar.open("x", encoding="utf-8") as archivo:
        json.dump(informe, archivo, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
