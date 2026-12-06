"""
Mide el reconocimiento de voz de KALIX con tu voz y tu micrófono.

    # Órdenes cortas: las que fallan. Te va pidiendo cada una.
    venv\\Scripts\\python.exe herramientas/comparar_stt.py --ordenes
    venv\\Scripts\\python.exe herramientas/comparar_stt.py --ordenes --repeticiones 5

    # Dictado libre, comparando Whisper contra Google
    venv\\Scripts\\python.exe herramientas/comparar_stt.py --libre

    # Probar otro modelo sin tocar la configuración de KALIX
    venv\\Scripts\\python.exe herramientas/comparar_stt.py --ordenes --modelo medium

Por qué existe
--------------
Medir con audio sintético no vale para decidir. Un TTS vocaliza perfecto,
sin ruido de fondo ni acento ni la prisa con la que uno le habla de verdad
a un asistente. La comparación que sirve es esta: tu voz, tu micrófono, tu
habitación y las órdenes que usas a diario.

Sobre no repetir los parámetros
-------------------------------
Esta herramienta NO tiene su propia copia de los ajustes del decodificador:
llama al mismo método que usa KALIX al escucharte
(`VoiceEngine._transcribir_con_whisper`). Antes sí los duplicaba, y se
quedó atrás: seguía midiendo con `beam_size=1` cuando KALIX ya usaba 5.
Una herramienta de medida desincronizada es peor que no tener ninguna,
porque da números con aspecto de verdad.

Se construye un VoiceEngine "hueco" (sin altavoces ni event loop de voz)
justo con los atributos que necesita la transcripción.
"""
import argparse
import sys
import time
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import speech_recognition as sr  # noqa: E402

# Se importa aquí y no dentro de la función para que el saludo de pygame
# -que voice_engine arrastra- salga antes de la tabla y no en mitad de ella.
from voice_engine import VoiceEngine  # noqa: E402

#: Las órdenes que más importan: un fallo aquí o es peligroso (apágate) o
#: rompe la interrupción (cancelar). Se miden aparte del dictado libre
#: porque son el caso difícil -palabras de un segundo- y el que se puede
#: arreglar con vocabulario cerrado.
ORDENES_CRITICAS = [
    "apágate",
    "cancelar",
    "para",
    "cállate",
    "confirmar",
    "adelante",
    "abre spotify",
    "qué hora es",
]


def esqueleto_del_nucleo():
    """
    Un NeuralThread con lo justo para consultar la tabla de intenciones.

    __new__ y no NeuralThread(): el constructor abre la cámara, la base de
    datos, ChromaDB y las credenciales de Google. Aquí solo hace falta la
    tabla de intenciones, y para construirla basta con `simplificador`,
    que es lo único que mira una condición del registro.

    Devuelve None si algo falla, y quien llame decide si sigue sin ello.
    Se construye aquí, en un solo sitio, porque hay más de una herramienta
    que lo necesita: si NeuralThread pide mañana otro atributo, se añade
    una vez.
    """
    import types

    try:
        from kalix_neural import NeuralThread

        esqueleto = NeuralThread.__new__(NeuralThread)
        esqueleto.simplificador = types.SimpleNamespace(activa=False)
        esqueleto.registro = esqueleto._construir_registro()
        return esqueleto
    except Exception as e:
        print(f"  AVISO: no pude cargar la tabla de intenciones ({e}).")
        print("  Se mide SIN la segunda pasada, así que el número saldrá")
        print("  más bajo que lo que hace KALIX de verdad.\n")
        return None


def piezas_del_nucleo():
    """
    El resolutor de órdenes y el vocabulario, sin arrancar KALIX entero.

    Hacen falta para que la medición incluya la SEGUNDA PASADA: sin ellos
    el motor transcribe una sola vez, y eso ya no es lo que KALIX hace al
    escucharte. Medir sin la segunda pasada daría un número más bajo que
    el real y llevaría a arreglar lo que ya está arreglado.

    Devuelve (comprobar_orden, hotwords) o (None, "") si algo falla: sin
    estas piezas la herramienta sigue midiendo, avisando de que va sin
    segunda pasada.
    """
    esqueleto = esqueleto_del_nucleo()
    if esqueleto is None:
        return None, ""
    return esqueleto._reconoce_orden, esqueleto._vocabulario_de_ordenes()


def motor_hueco(modelo, computo, con_segunda_pasada=True):
    """
    Un VoiceEngine con lo justo para transcribir.

    __new__ y no __init__: el constructor abre pygame, el micrófono y un
    hilo con su event loop. Aquí solo hace falta la parte de Whisper, y
    llamarla de verdad es lo que garantiza que se mide lo que KALIX hace.

    Ojo con este atajo: al saltarse __init__, el objeto se queda sin los
    atributos que se creen ahí. Ya pasó una vez -la segunda pasada añadió
    dos y la herramienta empezó a devolver "(falló)" en todos los turnos-.
    Por eso VoiceEngine los declara ahora a nivel de CLASE y por eso existe
    el test de tests/test_herramienta_medida.py.
    """
    import threading

    motor = VoiceEngine.__new__(VoiceEngine)
    motor.whisper_modelo = modelo
    motor.whisper_computo = computo
    motor._whisper = None
    motor._whisper_lock = threading.Lock()
    motor._whisper_config_lock = threading.Lock()
    motor._whisper_generacion = 0
    motor._whisper_roto = False

    if con_segunda_pasada:
        motor.comprobar_orden, motor.hotwords_ordenes = piezas_del_nucleo()
    return motor


def sin_tildes(texto):
    prot = (texto or "").replace("ñ", "\0n").replace("Ñ", "\0N")
    limpio = "".join(c for c in unicodedata.normalize("NFD", prot)
                     if unicodedata.category(c) != "Mn")
    return limpio.replace("\0n", "ñ").replace("\0N", "Ñ")


def igual_para_kalix(oido, esperado):
    """
    ¿KALIX daría esto por la orden esperada?

    Desde que el emparejado ignora las tildes, "apagate" vale igual que
    "apágate". Comparar exigiendo el acento contaría como fallo algo que
    en realidad funciona, y llevaría a arreglar lo que no está roto.
    """
    return sin_tildes((oido or "").lower()) == sin_tildes(esperado.lower())


def transcribir_whisper(motor, audio):
    inicio = time.perf_counter()
    texto = motor._transcribir_con_whisper(audio)
    return (texto if texto is not None else "(falló)",
            (time.perf_counter() - inicio) * 1000)


def transcribir_google(reconocedor, audio):
    inicio = time.perf_counter()
    try:
        texto = reconocedor.recognize_google(audio, language="es-ES")
    except sr.UnknownValueError:
        texto = "(no entendió nada)"
    except Exception as e:
        texto = f"(falló: {type(e).__name__})"
    return texto, (time.perf_counter() - inicio) * 1000


def preparar_microfono(umbral_forzado=None):
    """
    Monta el micrófono COMO LO MONTA KALIX, no como le apetezca a la
    herramienta.

    Esto es más importante de lo que parece. La versión anterior creaba un
    reconocedor suyo y auto-calibraba siempre, así que ignoraba el
    `energy_threshold` del Panel de Control: se podía cambiar el umbral,
    volver a medir, y ver exactamente los mismos números. La herramienta
    decía estar midiendo KALIX y medía otra cosa.

    `umbral_forzado` permite probar un valor sin tocar la configuración,
    para poder comparar dos umbrales en la misma sesión.
    """
    from config_manager import ConfigManager

    config = ConfigManager()
    reconocedor = sr.Recognizer()

    indice = int(config.get("Voice", "mic_index", -1))
    microfono = (sr.Microphone() if indice is None or indice < 0
                 else sr.Microphone(device_index=indice))
    nombre_mic = ("predeterminado de Windows" if indice < 0
                  else f"#{indice}")

    umbral = (umbral_forzado if umbral_forzado is not None
              else int(config.get("Voice", "energy_threshold") or 0))

    if umbral > 0:
        # Umbral manual: igual que KALIX, se desactiva el ajuste dinámico
        # para que no lo pise.
        reconocedor.energy_threshold = umbral
        reconocedor.dynamic_energy_threshold = False
        origen = ("forzado con --umbral" if umbral_forzado is not None
                  else "de tu kalix_config.json")
        print(f"Micrófono: {nombre_mic}")
        print(f"Umbral:    {umbral}  ({origen})\n")
        return reconocedor, microfono

    print(f"Micrófono: {nombre_mic}")
    print("Calibrando el ruido de fondo, no digas nada...")
    with microfono as fuente:
        reconocedor.adjust_for_ambient_noise(fuente, duration=1)
    medido = reconocedor.energy_threshold
    print(f"Umbral:    {medido:.0f}  (automático, como al arrancar KALIX)")

    if medido < VoiceEngine.UMBRAL_SOSPECHOSO:
        print()
        print(f"  AVISO: por debajo de {VoiceEngine.UMBRAL_SOSPECHOSO} la grabación se")
        print("  dispara con el ruido de la habitación y puede empezar ANTES")
        print("  de que hables, capturando la palabra a medias. Prueba a")
        print(f"  repetir esto con  --umbral {max(int(medido * 1.2), 400)}")
    print()
    return reconocedor, microfono


def grabar(reconocedor, microfono, segundos=6):
    with microfono as fuente:
        try:
            return reconocedor.listen(fuente, timeout=8,
                                      phrase_time_limit=segundos)
        except sr.WaitTimeoutError:
            return None


# ======================================================================
# MODO ÓRDENES
# ======================================================================
def modo_ordenes(args, motor):
    reconocedor, microfono = preparar_microfono(args.umbral)

    print(f"Te voy a pedir {len(ORDENES_CRITICAS)} órdenes, "
          f"{args.repeticiones} veces cada una.")
    print("Dilas como se las dirías a KALIX de verdad: mismo sitio, mismo")
    print("tono, misma prisa. Ctrl+C para cortar y ver lo que lleve.\n")

    marcador = {orden: {"aciertos": 0, "intentos": 0, "oido": []}
                for orden in ORDENES_CRITICAS}
    latencias = []

    try:
        for vuelta in range(1, args.repeticiones + 1):
            print(f"--- vuelta {vuelta}/{args.repeticiones} ---")
            for orden in ORDENES_CRITICAS:
                print(f"  Di «{orden}»...", end=" ", flush=True)
                audio = grabar(reconocedor, microfono)
                if audio is None:
                    print("(no oí nada, salto)")
                    continue

                texto, ms = transcribir_whisper(motor, audio)
                latencias.append(ms)
                marca = marcador[orden]
                marca["intentos"] += 1
                if igual_para_kalix(texto, orden):
                    marca["aciertos"] += 1
                    print(f"ok  ({ms:.0f} ms)")
                else:
                    marca["oido"].append(texto)
                    print(f"NO  oyó {texto!r}  ({ms:.0f} ms)")
            print()
    except KeyboardInterrupt:
        print("\n(cortado)\n")

    resumen_ordenes(marcador, latencias, args)


def resumen_ordenes(marcador, latencias, args):
    medidos = {o: m for o, m in marcador.items() if m["intentos"]}
    if not medidos:
        print("No se midió nada.")
        return

    print("=" * 64)
    print(f"MODELO: {args.modelo} ({args.computo})")
    if args.umbral is not None:
        print(f"UMBRAL: {args.umbral} (forzado)")
    print()
    print(f"{'orden':16} {'acierto':>10}   qué oyó cuando falló")
    print("-" * 64)
    total_ok = total = 0
    for orden, marca in medidos.items():
        total_ok += marca["aciertos"]
        total += marca["intentos"]
        # list(dict.fromkeys(...)) quita repetidos conservando el orden;
        # un dict no se puede rebanar directamente.
        distintos = list(dict.fromkeys(marca["oido"]))[:3]
        fallos = ", ".join(repr(t) for t in distintos)
        print(f"{orden:16} {marca['aciertos']:>4}/{marca['intentos']:<5}   {fallos}")
    print("-" * 64)
    porcentaje = 100 * total_ok / total if total else 0
    print(f"{'TOTAL':16} {total_ok:>4}/{total:<5}   {porcentaje:.0f}%")
    if latencias:
        print(f"\nLatencia media: {sum(latencias)/len(latencias):.0f} ms")
    print("=" * 64)
    print("\nLas tildes NO cuentan como fallo: KALIX ya empareja sin ellas.")
    print("Lo que ves aquí son fallos de verdad.")
    print("\nPara comparar con otro modelo, repite con --modelo medium.")


# ======================================================================
# MODO LIBRE (el de siempre: Whisper contra Google)
# ======================================================================
def modo_libre(args, motor):
    reconocedor, microfono = preparar_microfono(args.umbral)

    print("Di tus órdenes de siempre, una por turno. Ctrl+C para terminar.\n")
    resultados = []
    try:
        for numero in range(1, args.veces + 1):
            print(f"[{numero}/{args.veces}] Habla...", end=" ", flush=True)
            audio = grabar(reconocedor, microfono, segundos=10)
            if audio is None:
                print("(nada)")
                continue
            print("procesando...")

            texto_w, ms_w = transcribir_whisper(motor, audio)
            texto_g, ms_g = transcribir_google(reconocedor, audio)
            resultados.append((texto_w, ms_w, texto_g, ms_g))

            print(f"    whisper  {ms_w:>6.0f} ms   {texto_w}")
            print(f"    google   {ms_g:>6.0f} ms   {texto_g}")
            print(f"    {'coinciden' if igual_para_kalix(texto_w, texto_g) else 'DIFIEREN'}\n")
    except KeyboardInterrupt:
        print("\n(cortado)\n")

    resumen_libre(resultados)


def resumen_libre(resultados):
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
    iguales = sum(1 for r in con_voz if igual_para_kalix(r[0], r[2]))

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


def main():
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--ordenes", action="store_true",
                        help="mide las órdenes cortas críticas (por defecto)")
    parser.add_argument("--libre", action="store_true",
                        help="dictado libre, comparando con Google")
    parser.add_argument("--repeticiones", type=int, default=3,
                        help="veces que se pide cada orden (por defecto: 3)")
    parser.add_argument("--modelo", default="small",
                        help="tiny | base | small | medium | large-v3-turbo | large-v3")
    parser.add_argument("--computo", default="int8")
    parser.add_argument("--veces", type=int, default=10,
                        help="turnos del modo libre (por defecto: 10)")
    parser.add_argument("--umbral", type=int, default=None,
                        help="fuerza el umbral de escucha solo para esta "
                             "medición, sin tocar kalix_config.json")
    args = parser.parse_args()

    # El motor se crea UNA vez y se pasa. Antes se creaba aquí para
    # precargar el modelo y otra vez dentro del modo, así que Whisper se
    # cargaba dos veces y el primer turno medía el doble de latencia.
    print(f"Cargando Whisper '{args.modelo}' ({args.computo})...")
    inicio = time.perf_counter()
    motor = motor_hueco(args.modelo, args.computo)
    motor._cargar_whisper()
    print(f"  listo en {time.perf_counter() - inicio:.1f}s")
    if motor.comprobar_orden is None:
        print("  (SIN segunda pasada)\n")
    else:
        print(f"  segunda pasada activa: vocabulario de "
              f"{len(motor.hotwords_ordenes.split())} palabras\n")

    if args.libre:
        modo_libre(args, motor)
    else:
        modo_ordenes(args, motor)


if __name__ == "__main__":
    main()
