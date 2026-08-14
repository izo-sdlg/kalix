"""
Compara Whisper local contra el motor de Google, con tu voz y tu micrófono.

    venv\\Scripts\\python.exe herramientas/comparar_stt.py
    venv\\Scripts\\python.exe herramientas/comparar_stt.py --modelo base --veces 15

Por qué existe: medir con audio sintético no vale. Un TTS vocaliza
perfecto, sin ruido de fondo ni acento ni la prisa con la que uno le
habla de verdad a un asistente. Los dos motores salen bordados y no se
aprende nada. La comparación que sirve es esta: tu voz, tu micrófono, tu
habitación y las órdenes que usas a diario.

Cada frase se graba UNA vez y se transcribe con los dos motores, así que
comparan exactamente el mismo audio. Con Ctrl+C se corta y se imprime el
resumen de lo que lleve.
"""
import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import speech_recognition as sr  # noqa: E402


def transcribir_google(reconocedor, audio):
    inicio = time.perf_counter()
    try:
        texto = reconocedor.recognize_google(audio, language="es-ES")
    except sr.UnknownValueError:
        texto = "(no entendió nada)"
    except Exception as e:
        texto = f"(falló: {type(e).__name__})"
    return texto, (time.perf_counter() - inicio) * 1000


def transcribir_whisper(modelo, audio):
    import numpy as np
    from voice_engine import VoiceEngine

    crudo = audio.get_raw_data(convert_rate=16000, convert_width=2)
    muestras = np.frombuffer(crudo, dtype=np.int16).astype(np.float32) / 32768.0

    inicio = time.perf_counter()
    segmentos, _ = modelo.transcribe(muestras, language="es", beam_size=1,
                                     vad_filter=True,
                                     condition_on_previous_text=False)
    texto = VoiceEngine.normalizar_transcripcion(
        " ".join(s.text for s in segmentos))
    return texto or "(no entendió nada)", (time.perf_counter() - inicio) * 1000


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--modelo", default="small",
                        help="tiny | base | small | medium (por defecto: small)")
    parser.add_argument("--computo", default="int8")
    parser.add_argument("--veces", type=int, default=10,
                        help="cuántas frases grabar (por defecto: 10)")
    args = parser.parse_args()

    from faster_whisper import WhisperModel

    print(f"Cargando Whisper '{args.modelo}' ({args.computo})...")
    inicio = time.perf_counter()
    modelo = WhisperModel(args.modelo, device="cpu", compute_type=args.computo)
    print(f"  listo en {time.perf_counter() - inicio:.1f}s\n")

    reconocedor = sr.Recognizer()
    microfono = sr.Microphone()

    print("Calibrando el ruido de fondo, no digas nada...")
    with microfono as fuente:
        reconocedor.adjust_for_ambient_noise(fuente, duration=1)
    print(f"  umbral: {reconocedor.energy_threshold:.0f}\n")

    print("Di tus órdenes de siempre, una por turno. Ctrl+C para terminar.\n")

    resultados = []
    try:
        for numero in range(1, args.veces + 1):
            print(f"[{numero}/{args.veces}] Habla...", end=" ", flush=True)
            with microfono as fuente:
                try:
                    audio = reconocedor.listen(fuente, timeout=10,
                                               phrase_time_limit=10)
                except sr.WaitTimeoutError:
                    print("(nada)")
                    continue
            print("procesando...")

            texto_w, ms_w = transcribir_whisper(modelo, audio)
            texto_g, ms_g = transcribir_google(reconocedor, audio)
            resultados.append((texto_w, ms_w, texto_g, ms_g))

            print(f"    whisper  {ms_w:>6.0f} ms   {texto_w}")
            print(f"    google   {ms_g:>6.0f} ms   {texto_g}")
            print(f"    {'coinciden' if texto_w.lower() == texto_g.lower() else 'DIFIEREN'}\n")
    except KeyboardInterrupt:
        print("\n(cortado)\n")

    if not resultados:
        print("No se grabó nada.")
        return

    media_w = sum(r[1] for r in resultados) / len(resultados)
    media_g = sum(r[3] for r in resultados) / len(resultados)
    iguales = sum(1 for r in resultados if r[0].lower() == r[2].lower())

    print("=" * 60)
    print(f"Frases:            {len(resultados)}")
    print(f"Latencia whisper:  {media_w:>7.0f} ms")
    print(f"Latencia google:   {media_g:>7.0f} ms")
    print(f"Coinciden:         {iguales}/{len(resultados)}")
    print("=" * 60)
    print("\nEn las que difieren, mira cuál acertó: esa es la comparación")
    print("que decide, no la latencia. Whisper además funciona sin internet")
    print("y no manda tu voz a ningún sitio.")
    print("\nPara quedarte con uno, en kalix_config.json:")
    print('    "Voice": { "motor_stt": "whisper" }   o   "google"')


if __name__ == "__main__":
    main()
