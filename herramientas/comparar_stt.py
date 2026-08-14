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

# Se importa aquí y no dentro de la función para que el saludo de pygame
# -que voice_engine arrastra- salga antes de la tabla y no en mitad de ella.
from voice_engine import VoiceEngine  # noqa: E402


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

    # Los turnos que no capturaron voz se cuentan aparte. Promediar su
    # latencia con la del resto engaña: Whisper tarda 3 ms en no
    # transcribir silencio, y eso hundía la media hasta parecer que iba
    # tan rápido como Google cuando en realidad tarda el doble.
    con_voz = [r for r in resultados if not r[0].startswith("(")]
    vacios = len(resultados) - len(con_voz)

    print("=" * 60)
    print(f"Turnos grabados:   {len(resultados)}")
    if vacios:
        print(f"  sin voz:         {vacios}  (se ignoran en las medias)")
    print(f"  con voz:         {len(con_voz)}")

    if not con_voz:
        print("\nNinguno capturó voz. El umbral de ruido está bajo y la")
        print("grabación se dispara sola. Sube Voice.energy_threshold en")
        print("kalix_config.json (prueba 400-800) y repite.")
        print("=" * 60)
        return

    media_w = sum(r[1] for r in con_voz) / len(con_voz)
    media_g = sum(r[3] for r in con_voz) / len(con_voz)
    iguales = sum(1 for r in con_voz if r[0].lower() == r[2].lower())

    print()
    print(f"Latencia whisper:  {media_w:>7.0f} ms")
    print(f"Latencia google:   {media_g:>7.0f} ms")
    print(f"Coinciden:         {iguales}/{len(con_voz)}")

    if vacios >= len(resultados) / 2:
        print()
        print(f"AVISO: {vacios} de {len(resultados)} turnos se dispararon sin")
        print("voz. El umbral de ruido está bajo y estás midiendo con la")
        print("mitad de la muestra. Sube Voice.energy_threshold y repite.")
    print("=" * 60)
    print("\nEn las que difieren, mira cuál acertó: esa es la comparación")
    print("que decide, no la latencia. Whisper además funciona sin internet")
    print("y no manda tu voz a ningún sitio.")
    print("\nPara quedarte con uno, en kalix_config.json:")
    print('    "Voice": { "motor_stt": "whisper" }   o   "google"')


if __name__ == "__main__":
    main()
