"""
Mide si el seguimiento de manos sirve con TU cámara, TU luz y TU escritorio.

    # Descargar los modelos (una vez, ~15 MB en total)
    venv\\Scripts\\python.exe herramientas/probar_gestos.py --descargar

    # Ver la mano dibujada en vivo. ESC para salir.
    venv\\Scripts\\python.exe herramientas/probar_gestos.py --ventana

    # Medida a ciegas: 20 segundos y una tabla de números
    venv\\Scripts\\python.exe herramientas/probar_gestos.py --medir 20

    # Lo mismo, pero clasificando gestos en vez de solo puntos
    venv\\Scripts\\python.exe herramientas/probar_gestos.py --ventana --gestos

    # Guion guiado: te pide cada gesto y puntua uno por uno. El mas fiable.
    venv\\Scripts\\python.exe herramientas/probar_gestos.py --guiado

    # Dos manos: coste, y si la lateralidad aguanta para "cada mano un objetivo"
    venv\\Scripts\\python.exe herramientas/probar_gestos.py --ventana --gestos --manos 2

    # Los dos deslizamientos, con el interprete de KALIX de verdad en marcha
    venv\\Scripts\\python.exe herramientas/probar_gestos.py --deslizar

    # La contraria: cuanto se dispara SOLO en 5 minutos de vida normal
    venv\\Scripts\\python.exe herramientas/probar_gestos.py --silencio 5

Por qué existe
--------------
Los vídeos de control por gestos se graban con buena luz, una webcam cara y
la mano a 40 cm del objetivo. La pregunta que decide si esto entra en KALIX
no es "¿funciona MediaPipe?" -claro que funciona-, sino "¿funciona a la
distancia a la que yo me siento, con la luz que tengo, sin que se me caiga
la detección cada dos segundos?". Eso solo se sabe midiéndolo aquí.

Los tres números que importan
-----------------------------
    cobertura   % de fotogramas en los que encuentra la mano. Por debajo
                del 90% con la mano quieta y visible, los gestos van a
                sentirse rotos: no es que falle el gesto, es que la mano
                desaparece a mitad.

    latencia    ms desde que el fotograma existe hasta que hay resultado.
                Por debajo de ~100 ms de mano-a-acción se siente inmediato;
                por encima de ~200 ms se siente que el PC va detrás de ti.

    CPU         cuánto núcleo se come el bucle. KALIX ya comparte máquina
                con Whisper y EasyOCR; si esto pide un núcleo entero, hay
                que bajar los fps antes de plantearse nada más.

Sobre la API
------------
MediaPipe 1.0 ELIMINÓ `mediapipe.solutions` (el `mp.solutions.hands` de
todos los tutoriales). Solo existe la API de Tasks, que necesita un fichero
de modelo `.task` en disco. Por eso hace falta `--descargar` y por eso
aquí se dibujan los huesos a mano: ya no viene `drawing_utils`.

Esta es una sonda: se ejecuta, escupe números y se va. No modifica nada de
KALIX, pero sí lo IMPORTA -la fórmula del pellizco, y en `--deslizar` el
intérprete entero-, porque una herramienta de medida con su propia copia de
lo que mide se desincroniza y da números con aspecto de verdad.
"""
import argparse
import io
import statistics
import sys
import time
import urllib.request
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

import kalix_console  # noqa: F401,E402
import cv2  # noqa: E402

# La fórmula del pellizco y los dos índices que la definen viven en el
# motor, no aquí: los umbrales del clic salieron de esta sonda, así que las
# dos tienen que calcular lo mismo por construcción y no por disciplina.
from gestos_engine import INDICE, PULGAR, InterpreteDeGestos, pellizco  # noqa: E402
# El traductor MediaPipe -> Mano tambien se importa en vez de copiarse: el
# modo --deslizar hace correr el interprete de KALIX tal cual, y una sonda
# que traduzca a su manera mediria su traduccion.
from gestos_camara import manos_desde_resultado  # noqa: E402
from gestos_registro import RegistroDeGestos  # noqa: E402

from collections import deque  # noqa: E402

CARPETA_MODELOS = RAIZ / "modelos"

#: Los dos modelos oficiales de MediaPipe. El primero da los 21 puntos de
#: la mano; el segundo da además una etiqueta de gesto ya entrenada.
MODELOS = {
    "manos": (
        "hand_landmarker.task",
        "https://storage.googleapis.com/mediapipe-models/hand_landmarker/"
        "hand_landmarker/float16/1/hand_landmarker.task",
    ),
    "gestos": (
        "gesture_recognizer.task",
        "https://storage.googleapis.com/mediapipe-models/gesture_recognizer/"
        "gesture_recognizer/float16/1/gesture_recognizer.task",
    ),
}

#: Topología de la mano: qué punto se une con cuál para dibujar el esqueleto.
#: Venía en mp.solutions.hands.HAND_CONNECTIONS, que ya no existe.
HUESOS = [
    (0, 1), (1, 2), (2, 3), (3, 4),            # pulgar
    (0, 5), (5, 6), (6, 7), (7, 8),            # índice
    (5, 9), (9, 10), (10, 11), (11, 12),       # corazón
    (9, 13), (13, 14), (14, 15), (15, 16),     # anular
    (13, 17), (17, 18), (18, 19), (19, 20),    # meñique
    (0, 17),                                   # base de la palma
]

#: Marca los pasos del guion que no se puntúan contra el clasificador, sino
#: midiendo la distancia del pellizco.
MIDE_PELLIZCO = "<pellizco>"

#: El guion del modo guiado.
#:
#: Existe porque la primera medida de 20 segundos no sirvió para decidir
#: nada: el usuario alternaba cuatro gestos a ojo y el informe solo decía
#: "Open_Palm x404, None x149". Sin saber QUÉ se estaba haciendo en cada
#: fotograma, un fallo del clasificador y una pose mal hecha son
#: indistinguibles.
#:
#: Los siete primeros son las etiquetas exactas que trae labels.txt dentro
#: del modelo. Los dos últimos no son gestos del clasificador: miden la
#: separación pulgar-índice en sus dos extremos, que es de donde sale el
#: umbral del clic.
#:
#: El texto va sin tildes a propósito: cv2.putText solo dibuja ASCII y
#: convierte cualquier otra cosa en interrogantes.
GUION = [
    ("Open_Palm", "PALMA ABIERTA", "mano abierta, dedos separados, palma a la camara"),
    ("Closed_Fist", "PUNO CERRADO", "puno cerrado, nudillos hacia la camara"),
    ("Pointing_Up", "SENALAR ARRIBA", "solo el indice estirado hacia arriba"),
    ("Thumb_Up", "PULGAR ARRIBA", "puno de lado, pulgar hacia arriba"),
    ("Thumb_Down", "PULGAR ABAJO", "lo mismo, pulgar hacia abajo"),
    ("Victory", "VICTORIA", "indice y corazon en V, los demas cerrados"),
    ("ILoveYou", "TE QUIERO", "pulgar, indice y menique fuera; corazon y anular doblados"),
    (MIDE_PELLIZCO, "PELLIZCO CERRADO", "yema del pulgar TOCANDO la del indice"),
    (MIDE_PELLIZCO, "PELLIZCO ABIERTO", "pulgar e indice bien separados"),
]


def descargar_modelos():
    """Trae los .task de la nube de MediaPipe. Solo hace falta una vez."""
    CARPETA_MODELOS.mkdir(exist_ok=True)
    for nombre, url in MODELOS.values():
        destino = CARPETA_MODELOS / nombre
        if destino.exists():
            print(f"  ya estaba  {nombre} ({destino.stat().st_size / 1e6:.1f} MB)")
            continue
        print(f"  bajando    {nombre} ...", end="", flush=True)
        urllib.request.urlretrieve(url, destino)
        print(f" {destino.stat().st_size / 1e6:.1f} MB")
    print(f"\nModelos en {CARPETA_MODELOS}")


def _exigir_modelo(nombre):
    ruta = CARPETA_MODELOS / nombre
    if not ruta.exists():
        print(f"[FALTA] No encuentro {ruta}")
        print("        Ejecuta primero:  --descargar")
        raise SystemExit(1)
    return str(ruta)


def crear_detector(usar_gestos, num_manos=1):
    """
    Construye el detector en modo VIDEO.

    VIDEO y no IMAGE a propósito: en modo VIDEO, MediaPipe reutiliza la
    posición del fotograma anterior para no volver a buscar la mano desde
    cero cada vez. Es más rápido y mucho más estable, y es el modo que se
    usaría de verdad en un bucle de webcam. Medir en IMAGE daría números
    peores que la realidad.

    Devuelve (detector, procesar, es_gestos). `procesar` viene ya resuelto
    porque los dos detectores NO comparten el nombre del método: el de
    manos es `detect_for_video` y el de gestos `recognize_for_video`.
    Suponer que era el mismo costó un AttributeError en la primera prueba.
    """
    from mediapipe.tasks.python import BaseOptions
    from mediapipe.tasks.python import vision

    if usar_gestos:
        ruta = _exigir_modelo(MODELOS["gestos"][0])
        opciones = vision.GestureRecognizerOptions(
            base_options=BaseOptions(model_asset_path=ruta),
            running_mode=vision.RunningMode.VIDEO,
            num_hands=num_manos,
        )
        detector = vision.GestureRecognizer.create_from_options(opciones)
        return detector, detector.recognize_for_video, True

    ruta = _exigir_modelo(MODELOS["manos"][0])
    opciones = vision.HandLandmarkerOptions(
        base_options=BaseOptions(model_asset_path=ruta),
        running_mode=vision.RunningMode.VIDEO,
        num_hands=num_manos,
    )
    detector = vision.HandLandmarker.create_from_options(opciones)
    return detector, detector.detect_for_video, False


def abrir_camara(indice=0):
    cap = cv2.VideoCapture(indice, cv2.CAP_DSHOW)
    time.sleep(1.5)  # ajuste de exposición, igual que en vision_engine
    if not cap.isOpened():
        print(f"[FALLO] No pude abrir la cámara {indice}.")
        print("        Si KALIX está abierto con el Modo Centinela activo, la tiene ocupada:")
        print("        en Windows dos procesos no pueden abrir la misma webcam.")
        raise SystemExit(1)
    return cap


def _a_imagen_mp(marco_bgr):
    import mediapipe as mp
    rgb = cv2.cvtColor(marco_bgr, cv2.COLOR_BGR2RGB)
    return mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)


def _puntos_en_pixeles(mano, ancho, alto):
    return [(int(p.x * ancho), int(p.y * alto)) for p in mano]


def _pellizco(pts):
    """
    El pellizco, calculado por el MISMO código que usa KALIX.

    Antes esta función tenía aquí su propia copia de la fórmula. Es
    exactamente el error contra el que avisa el docstring de
    `comparar_stt.py`: una herramienta de medida con su propia versión de
    lo que mide se desincroniza y empieza a dar números con aspecto de
    verdad. Los umbrales del clic salieron de aquí, así que la sonda y el
    motor tienen que estar calculando lo mismo por construcción.

    Devuelve 0.0 en vez de None cuando la mano no da para calcularlo: aquí
    el valor solo se promedia y se dibuja, y un None obligaría a filtrar en
    cinco sitios.
    """
    return pellizco(pts) or 0.0


#: Un color por lado, para ver de un vistazo si la lateralidad salta.
COLOR_LADO = {"Left": (255, 190, 0), "Right": (0, 190, 255)}
COLOR_SIN_LADO = (0, 220, 255)


def dibujar(marco, pts, etiqueta, valor_pellizco, lado=None):
    """
    Pinta una mano con su lectura al lado.

    El rótulo va anclado a la propia mano y no a la esquina del marco: con
    dos manos en cuadro, dos textos en la misma esquina se apilan uno sobre
    otro y no se sabe cuál es de quién. Fue justo lo que pasó en la primera
    prueba a dos manos.
    """
    alto, ancho = marco.shape[:2]
    color = COLOR_LADO.get(lado, COLOR_SIN_LADO)

    for a, b in HUESOS:
        cv2.line(marco, pts[a], pts[b], color, 2)
    for i, (x, y) in enumerate(pts):
        punta = (0, 0, 255) if i in (PULGAR, INDICE) else (255, 255, 255)
        cv2.circle(marco, (x, y), 4, punta, -1)
    cv2.line(marco, pts[PULGAR], pts[INDICE], (0, 0, 255), 1)

    # Esquina superior izquierda de la mano, empujada dentro del marco.
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    tx = max(4, min(min(xs), ancho - 200))
    ty = max(20, min(ys) - 26)

    if etiqueta:
        cv2.putText(marco, etiqueta, (tx, ty),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)
    cv2.putText(marco, f"pellizco {valor_pellizco:.2f}", (tx, min(ty + 20, alto - 6)),
                cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 255), 2)


def _manos_detectadas(res, es_gestos):
    """
    Normaliza la respuesta de los dos detectores a una lista de manos.

    Cada elemento es (puntos, etiqueta_de_gesto, lado, confianza_del_lado).
    Devuelve lista y no una sola mano porque el control "cada mano un
    objetivo" -Spotify con la izquierda, Opera con la derecha- necesita
    saber cuál es cuál, no solo que hay una.

    El `lado` sale de `res.handedness`, que MediaPipe clasifica en CADA
    fotograma por separado: no es un identificador que persiga a la mano.
    Si esa clasificación baila, la mano de Spotify se pone a mover Opera,
    y por eso la sonda la mide.
    """
    manos = res.hand_landmarks if res.hand_landmarks else []
    salida = []
    for i, puntos in enumerate(manos):
        etiqueta = None
        if es_gestos and getattr(res, "gestures", None) and i < len(res.gestures):
            top = res.gestures[i][0]
            etiqueta = f"{top.category_name} {top.score:.2f}"
        lado, conf = None, 0.0
        lateralidad = getattr(res, "handedness", None)
        if lateralidad and i < len(lateralidad) and lateralidad[i]:
            lado = lateralidad[i][0].category_name
            conf = lateralidad[i][0].score
        salida.append((puntos, etiqueta, lado, conf))
    return salida


def _resultado_manos(res, es_gestos):
    """La primera mano, para los modos que solo miran una."""
    manos = _manos_detectadas(res, es_gestos)
    if not manos:
        return None, None
    puntos, etiqueta, _, _ = manos[0]
    return puntos, etiqueta


def ejecutar(segundos, ventana, usar_gestos, camara, num_manos=1):
    import psutil

    detector, procesar, es_gestos = crear_detector(usar_gestos, num_manos)
    cap = abrir_camara(camara)
    proc = psutil.Process()
    proc.cpu_percent(None)  # primera llamada: arranca el contador

    latencias, pellizcos = [], []
    total = con_mano = 0
    gestos_vistos = {}
    # Estadística de lateralidad: cuántos fotogramas con cada número de
    # manos, con qué confianza se etiquetan, y los dos modos de fallo que
    # romperían "cada mano un objetivo".
    reparto = {0: 0, 1: 0, 2: 0}
    lados_conf = []
    saltos = 0            # la única mano cambió de lado entre fotogramas
    ambas_igual = 0       # las dos manos etiquetadas con el mismo lado
    lado_previo = None
    t0 = time.perf_counter()
    print(f"\nMidiendo {'con clasificador de gestos' if usar_gestos else 'solo puntos de la mano'}"
          f", hasta {num_manos} mano(s)"
          f"{' - ESC para salir' if ventana else ''}...\n")

    try:
        while True:
            transcurrido = time.perf_counter() - t0
            if segundos and transcurrido >= segundos:
                break
            ok, marco = cap.read()
            if not ok:
                break
            marco = cv2.flip(marco, 1)  # espejo: mover la mano a la derecha va a la derecha
            total += 1

            t_ini = time.perf_counter()
            res = procesar(_a_imagen_mp(marco), int(transcurrido * 1000))
            latencias.append((time.perf_counter() - t_ini) * 1000)

            manos = _manos_detectadas(res, es_gestos)
            reparto[min(len(manos), 2)] = reparto.get(min(len(manos), 2), 0) + 1
            if manos:
                con_mano += 1

            lados_este = []
            alto, ancho = marco.shape[:2]
            for puntos, etiqueta, lado, conf in manos:
                if etiqueta:
                    nombre = etiqueta.split()[0]
                    gestos_vistos[nombre] = gestos_vistos.get(nombre, 0) + 1
                if lado:
                    lados_este.append(lado)
                    lados_conf.append(conf)
                pts = _puntos_en_pixeles(puntos, ancho, alto)
                pellizcos.append(_pellizco(pts))
                if ventana:
                    rotulo = " ".join(x for x in (lado, etiqueta) if x)
                    dibujar(marco, pts, rotulo, _pellizco(pts), lado)

            # Dos manos con la misma etiqueta es físicamente imposible: es
            # el clasificador equivocándose, y el fallo que haría que la
            # mano de Spotify se pusiera a mover Opera.
            if len(lados_este) == 2 and lados_este[0] == lados_este[1]:
                ambas_igual += 1
            if len(lados_este) == 1:
                if lado_previo is not None and lados_este[0] != lado_previo:
                    saltos += 1
                lado_previo = lados_este[0]
            elif not lados_este:
                lado_previo = None

            if ventana:
                cv2.putText(marco, f"{total / max(transcurrido, 0.001):5.1f} fps",
                            (marco.shape[1] - 130, 30),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.6, (200, 200, 200), 2)
                cv2.imshow("KALIX - sonda de gestos (ESC para salir)", marco)
                if cv2.waitKey(1) & 0xFF == 27:
                    break
    except KeyboardInterrupt:
        print("\n(interrumpido)")
    finally:
        cpu = proc.cpu_percent(None)
        cap.release()
        cv2.destroyAllWindows()
        detector.close()

    informe(total, con_mano, time.perf_counter() - t0,
            latencias, pellizcos, cpu, gestos_vistos,
            reparto if num_manos > 1 else None,
            lados_conf, saltos, ambas_igual)


def informe(total, con_mano, duracion, latencias, pellizcos, cpu, gestos_vistos,
            reparto=None, lados_conf=None, saltos=0, ambas_igual=0):
    if not total:
        print("No se leyó ni un fotograma. ¿La cámara está ocupada?")
        return
    cobertura = con_mano / total * 100
    print("=" * 58)
    print(f"  fotogramas          {total} en {duracion:.1f} s  ->  {total / duracion:.1f} fps")
    print(f"  cobertura de mano   {cobertura:.1f} %  ({con_mano}/{total})")
    if latencias:
        peor = sorted(latencias)[min(int(len(latencias) * 0.95), len(latencias) - 1)]
        print(f"  latencia inferencia {statistics.mean(latencias):.1f} ms de media"
              f"   |  peor 5%: {peor:.1f} ms")
        print(f"  mano -> accion      ~{32 + statistics.mean(latencias):.0f} ms"
              f"   (32 ms de captura + inferencia)")
    print(f"  CPU del proceso     {cpu:.0f} % de un nucleo")
    if pellizcos:
        print(f"  pellizco            min {min(pellizcos):.2f}  max {max(pellizcos):.2f}"
              f"   (separacion entre cerrado y abierto)")
    if gestos_vistos:
        print("  gestos detectados   " + ", ".join(
            f"{g} x{n}" for g, n in sorted(gestos_vistos.items(), key=lambda kv: -kv[1])))
    if reparto:
        print(f"  manos por fotograma ninguna {reparto.get(0,0)}  "
              f"una {reparto.get(1,0)}  dos {reparto.get(2,0)}")
    if lados_conf:
        print(f"  confianza del lado  {statistics.mean(lados_conf):.2f} de media"
              f"   |  peor {min(lados_conf):.2f}")
        print(f"  lado inestable      {saltos} saltos izquierda<->derecha"
              f"   |  {ambas_igual} fotogramas con las dos manos del mismo lado")
    print("=" * 58)

    print("\nVeredicto:")
    if cobertura >= 90:
        print("  [OK]      Te ve de forma fiable. Los gestos discretos van a funcionar.")
    elif cobertura >= 70:
        print("  [REGULAR] Te pierde a ratos. Prueba con mas luz de frente o la mano mas cerca.")
    else:
        print("  [MALO]    Apenas te encuentra. Revisa luz y encuadre antes de seguir.")
    if latencias and statistics.mean(latencias) > 60:
        print("  [AVISO]   La inferencia va lenta; habria que bajar a 15 fps.")
    if cpu > 60:
        print("  [AVISO]   Se come demasiado nucleo para convivir con Whisper y EasyOCR.")
    if lados_conf:
        if ambas_igual or saltos > 2:
            print("  [AVISO]   La lateralidad baila: 'cada mano un objetivo' necesitaria")
            print("            seguir las manos por posicion, no fiarse de la etiqueta.")
        else:
            print("  [OK]      Lateralidad estable: se puede atar cada mano a su objetivo.")


def _cartel(marco, titulo, ayudas, pie, color):
    """
    Rótulo sobre el fotograma: qué hacer y en qué punto va la medida.

    `ayudas` admite varias líneas porque una instrucción por mano cabe mal
    en una sola: "una mano palma abierta, la otra puño" no dice cuál es
    cuál, y esa ambigüedad invalidó la primera medición del candado.
    """
    if isinstance(ayudas, str):
        ayudas = [ayudas]
    alto, ancho = marco.shape[:2]
    fondo = 38 + 20 * len(ayudas)
    cv2.rectangle(marco, (0, 0), (ancho, fondo), (0, 0, 0), -1)
    cv2.putText(marco, titulo, (12, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.8, color, 2)
    for i, linea in enumerate(ayudas):
        cv2.putText(marco, linea, (12, 50 + 20 * i),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.45, (215, 215, 215), 1)
    cv2.rectangle(marco, (0, alto - 34), (ancho, alto), (0, 0, 0), -1)
    cv2.putText(marco, pie, (12, alto - 12), cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)


def ejecutar_guiado(camara, prepara=3.0, mide=4.0):
    """
    Recorre el guion gesto a gesto y puntúa cada uno por separado.

    La ventana está siempre abierta a propósito: en la prueba a ciegas no
    se podía saber si un gesto fallaba o si la mano estaba fuera del
    encuadre, y esas dos cosas piden arreglos opuestos.
    """
    detector, procesar, _ = crear_detector(usar_gestos=True)
    cap = abrir_camara(camara)
    resultados = []
    t_global = time.perf_counter()

    print(f"\nGuion de {len(GUION)} pasos, {prepara:.0f} s para colocarte y "
          f"{mide:.0f} s de medida cada uno. ESC para abortar.\n")

    abortado = False
    try:
        for indice, (esperado, titulo, ayuda) in enumerate(GUION, 1):
            muestras = []
            t_paso = time.perf_counter()
            while True:
                fase_t = time.perf_counter() - t_paso
                if fase_t >= prepara + mide:
                    break
                ok, marco = cap.read()
                if not ok:
                    break
                marco = cv2.flip(marco, 1)

                res = procesar(_a_imagen_mp(marco),
                               int((time.perf_counter() - t_global) * 1000))
                mano, etiqueta = _resultado_manos(res, True)

                midiendo = fase_t >= prepara
                valor = None
                if mano is not None:
                    alto, ancho = marco.shape[:2]
                    pts = _puntos_en_pixeles(mano, ancho, alto)
                    valor = _pellizco(pts)
                    dibujar(marco, pts, etiqueta, valor)
                    if midiendo:
                        nombre = etiqueta.split()[0] if etiqueta else "None"
                        score = float(etiqueta.split()[1]) if etiqueta else 0.0
                        muestras.append((nombre, score, valor))
                elif midiendo:
                    muestras.append((None, 0.0, None))

                if midiendo:
                    pie = f"MIDIENDO  {prepara + mide - fase_t:.1f}s"
                    color = (0, 255, 0)
                else:
                    pie = f"preparate... {prepara - fase_t:.1f}s"
                    color = (0, 200, 255)
                _cartel(marco, f"[{indice}/{len(GUION)}] {titulo}", ayuda, pie, color)
                cv2.imshow("KALIX - guion de gestos (ESC para abortar)", marco)
                if cv2.waitKey(1) & 0xFF == 27:
                    abortado = True
                    break
            if abortado:
                break
            resultados.append((esperado, titulo, muestras))
            print(f"  [{indice}/{len(GUION)}] {titulo:22s} {len(muestras)} muestras")
    except KeyboardInterrupt:
        print("\n(interrumpido)")
    finally:
        cap.release()
        cv2.destroyAllWindows()
        detector.close()

    if abortado:
        print("\nAbortado: no hay informe con el guion a medias.")
        return
    informe_guiado(resultados)


def informe_guiado(resultados):
    """Tabla por gesto: acierto, con qué se confunde y qué pellizco da."""
    if not resultados:
        return
    print("\n" + "=" * 74)
    print(f"  {'gesto':<22}{'acierto':>9}{'confianza':>11}{'sin mano':>10}  confundido con")
    print("  " + "-" * 70)

    usables, fallidos = [], []
    pellizcos_paso = {}

    for esperado, titulo, muestras in resultados:
        if not muestras:
            print(f"  {titulo:<22}{'sin datos':>9}")
            continue
        con_mano = [m for m in muestras if m[0] is not None]
        sin_mano = len(muestras) - len(con_mano)
        valores = [m[2] for m in con_mano if m[2] is not None]

        if esperado == MIDE_PELLIZCO:
            pellizcos_paso[titulo] = valores
            resumen = (f"media {statistics.mean(valores):.2f}" if valores else "sin datos")
            print(f"  {titulo:<22}{'-':>9}{'-':>11}{sin_mano:>10}  {resumen}")
            continue

        aciertos = [m for m in con_mano if m[0] == esperado]
        pct = len(aciertos) / len(muestras) * 100 if muestras else 0
        conf = statistics.mean([m[1] for m in aciertos]) if aciertos else 0.0

        otros = {}
        for nombre, _, _ in con_mano:
            if nombre != esperado:
                otros[nombre] = otros.get(nombre, 0) + 1
        if otros:
            peor, veces = max(otros.items(), key=lambda kv: kv[1])
            confusion = f"{peor} ({veces / len(muestras) * 100:.0f}%)"
        else:
            confusion = "-"

        print(f"  {titulo:<22}{pct:>8.0f}%{conf:>11.2f}{sin_mano:>10}  {confusion}")
        (usables if pct >= 80 else fallidos).append((titulo, pct))

    print("=" * 74)

    print("\nVeredicto:")
    if usables:
        print("  Fiables (>=80%):  " + ", ".join(f"{t} {p:.0f}%" for t, p in usables))
    if fallidos:
        print("  NO fiables:       " + ", ".join(f"{t} {p:.0f}%" for t, p in fallidos))
        print("                    -> derivar estos de la geometria de los 21 puntos.")

    cerrado = pellizcos_paso.get("PELLIZCO CERRADO") or []
    abierto = pellizcos_paso.get("PELLIZCO ABIERTO") or []
    if cerrado and abierto:
        alto_c, bajo_a = max(cerrado), min(abierto)
        print(f"\n  Pellizco: cerrado llega hasta {alto_c:.2f}, abierto baja hasta {bajo_a:.2f}")
        if bajo_a > alto_c:
            print(f"    Separacion limpia. Umbrales con histeresis: "
                  f"cierra por debajo de {alto_c + (bajo_a - alto_c) * 0.33:.2f}, "
                  f"abre por encima de {alto_c + (bajo_a - alto_c) * 0.66:.2f}")
        else:
            print("    Los dos rangos se solapan: el umbral fijo daria clics fantasma.")


#: El guion del candado: (¿hay que sostener la palma?, gesto de la otra mano,
#: título, ayuda). Los dos últimos pasos son las pruebas NEGATIVAS, y son las
#: que de verdad deciden: un candado que se arma solo no sirve de nada.
#:
#: Cada paso dice qué hace CADA mano, por separado y nombrándolas. La primera
#: versión decía "una sola mano, la otra fuera de cuadro" sin aclarar cuál
#: quitar, y los pasos negativos salieron con un 71-98% de armado falso: no
#: se pudo saber si el candado se armaba solo o si el usuario había bajado la
#: mano equivocada. Una instrucción ambigua no produce una medida mala,
#: produce una medida que no significa nada.
GUION_CANDADO = [
    (True, "Closed_Fist", "CANDADO + PUNO",
     "IZQUIERDA: palma abierta hacia la camara, quieta",
     "DERECHA: puno cerrado, nudillos hacia la camara"),
    (True, "Pointing_Up", "CANDADO + SENALAR",
     "IZQUIERDA: palma abierta hacia la camara, quieta",
     "DERECHA: solo el indice estirado hacia arriba"),
    (True, "Victory", "CANDADO + VICTORIA",
     "IZQUIERDA: palma abierta hacia la camara, quieta",
     "DERECHA: indice y corazon en V, los demas cerrados"),
    (True, MIDE_PELLIZCO, "CANDADO + PELLIZCO",
     "IZQUIERDA: palma abierta hacia la camara, NO la muevas",
     "DERECHA: yema del pulgar TOCANDO la del indice"),
    (False, "Closed_Fist", "SIN CANDADO: SOLO PUNO",
     "IZQUIERDA: BAJALA. Fuera del encuadre por completo.",
     "DERECHA: puno cerrado. Debe ser la UNICA mano en cuadro."),
    (False, "Victory", "SIN CANDADO: SOLO VICTORIA",
     "IZQUIERDA: BAJALA. Fuera del encuadre por completo.",
     "DERECHA: en V. Debe ser la UNICA mano en cuadro."),
]


def _leer_candado(manos):
    """
    Decide si el candado está echado y qué hace la otra mano.

    A propósito NO mira la lateralidad. La medición a dos manos dio 3 saltos
    izquierda<->derecha y 5 fotogramas con las dos manos etiquetadas igual,
    con una confianza que en el peor caso bajó a 0,55 -una moneda al aire-.
    Atar el candado a "la mano izquierda" heredaría esa inestabilidad.

    La regla es posicional-libre: **cualquier** mano en palma abierta arma;
    cualquier otra mano que esté haciendo un gesto es la que actúa. Da igual
    cuál sea cuál, así que un salto de etiqueta no puede desarmarlo.
    """
    nombres = [(m[1].split()[0] if m[1] else "None") for m in manos]
    idx_palma = next((i for i, n in enumerate(nombres) if n == "Open_Palm"), None)
    accion, idx_accion = None, None
    for i, n in enumerate(nombres):
        if i != idx_palma and n != "None":
            accion, idx_accion = n, i
            break
    if idx_accion is None:
        idx_accion = next((i for i in range(len(manos)) if i != idx_palma), None)
    return idx_palma is not None, accion, idx_accion


def ejecutar_candado(camara, mide=4.0, prepara=10.0):
    """
    Mide el interruptor de hombre muerto: una mano arma, la otra actúa.

    Diez segundos para colocarse y cuatro de medida. Los diez segundos no
    son generosidad: la primera versión daba tres y el mismo paso salió con
    un 46% y un 84% en dos pasadas seguidas, porque se estaba midiendo a la
    vez si el candado funciona y si dio tiempo a ponerse.

    Tampoco se pide ninguna tecla. Pulsar algo obliga a sacar una mano del
    encuadre para alcanzar el teclado, y la mano tarda en volver: el paso
    CANDADO + PUNO salió con 1,8 manos de media y un 72% de armado, y buena
    parte de ese 28% era la mano regresando, no el candado fallando. Durante
    la cuenta atrás el pie de la ventana dice cuántas manos ve y se pone
    verde cuando la postura ya es la correcta, así que la confirmación
    existe sin tocar nada.

    Una vez empieza a medir se cuentan TODOS los fotogramas, incluidos
    aquellos en los que el seguimiento pierde una mano. Filtrarlos sería
    hacer trampa: si MediaPipe pierde la mano del candado 200 ms a mitad de
    una orden, en producción el candado se abre de verdad. Por eso el
    informe separa las dos causas -cuántos fotogramas llegaron con las manos
    esperadas, y de esos cuántos armaron- en vez de esconder una.
    """
    detector, procesar, _ = crear_detector(usar_gestos=True, num_manos=2)
    cap = abrir_camara(camara)
    resultados = []
    t_global = time.perf_counter()
    print(f"\nGuion del candado, {len(GUION_CANDADO)} pasos.")
    print(f"  {prepara:.0f} s para colocarte y {mide:.0f} s de medida en cada uno.")
    print("  El pie se pone VERDE cuando ya ve la postura correcta.")
    print("  No toques el teclado: quitar una mano del encuadre falsea la medida.")
    print("  ESC para abortar.\n")

    abortado = False
    try:
        for indice, paso in enumerate(GUION_CANDADO, 1):
            con_candado, esperado, titulo, ayuda_izq, ayuda_der = paso
            manos_esperadas = 2 if con_candado else 1
            muestras = []
            midiendo = False
            t_medida = 0.0
            t_paso = time.perf_counter()
            while True:
                ok, marco = cap.read()
                if not ok:
                    break
                marco = cv2.flip(marco, 1)
                res = procesar(_a_imagen_mp(marco),
                               int((time.perf_counter() - t_global) * 1000))
                manos = _manos_detectadas(res, True)
                armado, accion, idx_accion = _leer_candado(manos)

                alto, ancho = marco.shape[:2]
                pellizco_accion = None
                for i, (puntos, etiqueta, lado, _) in enumerate(manos):
                    pts = _puntos_en_pixeles(puntos, ancho, alto)
                    valor = _pellizco(pts)
                    if i == idx_accion:
                        pellizco_accion = valor
                    rotulo = " ".join(x for x in (lado, etiqueta) if x)
                    dibujar(marco, pts, rotulo, valor, lado)

                estado = "ARMADO" if armado else "cerrado"
                ahora = time.perf_counter()
                fase = ahora - t_paso
                if fase >= prepara:
                    if not midiendo:
                        midiendo = True
                        t_medida = ahora
                    queda = mide - (ahora - t_medida)
                    if queda <= 0:
                        break
                    muestras.append((armado, accion, pellizco_accion, len(manos)))
                    pie = f"MIDIENDO  {queda:.1f}s   ({estado})"
                    color = (0, 255, 0)
                else:
                    # Verde en cuanto la postura es la correcta: es la
                    # confirmación de que se puede dejar de ajustar, y no
                    # cuesta sacar una mano del encuadre para darla.
                    listo = len(manos) == manos_esperadas
                    pie = (f"preparate... {prepara - fase:4.1f}s   |   "
                           f"veo {len(manos)} de {manos_esperadas} mano(s)"
                           f"   |   candado: {estado}")
                    color = (0, 255, 0) if listo else (0, 200, 255)

                _cartel(marco, f"[{indice}/{len(GUION_CANDADO)}] {titulo}",
                        [ayuda_izq, ayuda_der], pie, color)
                cv2.imshow("KALIX - candado de dos manos (ESC para abortar)", marco)
                if (cv2.waitKey(1) & 0xFF) == 27:
                    abortado = True
                    break
            if abortado:
                break
            resultados.append((con_candado, esperado, titulo, muestras))
            print(f"  [{indice}/{len(GUION_CANDADO)}] {titulo:28s} {len(muestras)} muestras")
    except KeyboardInterrupt:
        print("\n(interrumpido)")
    finally:
        cap.release()
        cv2.destroyAllWindows()
        detector.close()

    if abortado:
        print("\nAbortado: no hay informe con el guion a medias.")
        return
    informe_candado(resultados)


def informe_candado(resultados):
    if not resultados:
        return
    print("\n" + "=" * 84)
    print(f"  {'paso':<30}{'manos ok':>10}{'armado':>9}{'armado*':>10}{'accion ok':>12}{'manos':>8}")
    print("  " + "-" * 80)
    print("  (* solo sobre los fotogramas que llegaron con las manos esperadas)")
    print("  " + "-" * 80)

    armados_falsos = []
    perdidas = []
    for con_candado, esperado, titulo, muestras in resultados:
        if not muestras:
            print(f"  {titulo:<30}{'sin datos':>10}")
            continue
        esperadas = 2 if con_candado else 1
        completos = [m for m in muestras if m[3] == esperadas]
        manos_ok = len(completos) / len(muestras) * 100
        armado_pct = sum(1 for m in muestras if m[0]) / len(muestras) * 100
        # El mismo dato descontando los fotogramas donde el seguimiento
        # perdió una mano: separa "no armó" de "no había mano que armara".
        armado_lim = (sum(1 for m in completos if m[0]) / len(completos) * 100
                      if completos else 0.0)
        manos_media = statistics.mean([m[3] for m in muestras])
        if con_candado:
            perdidas.append((titulo, manos_ok))

        if esperado == MIDE_PELLIZCO:
            valores = [m[2] for m in muestras if m[2] is not None]
            accion_txt = f"pel {statistics.mean(valores):.2f}" if valores else "-"
        elif con_candado:
            aciertos = sum(1 for m in muestras if m[1] == esperado)
            accion_txt = f"{aciertos / len(muestras) * 100:.0f}%"
        else:
            accion_txt = "-"

        print(f"  {titulo:<30}{manos_ok:>9.0f}%{armado_pct:>8.0f}%"
              f"{armado_lim:>9.0f}%{accion_txt:>12}{manos_media:>8.1f}")
        if not con_candado:
            armados_falsos.append((titulo, armado_pct))
    print("=" * 84)

    print("\nVeredicto:")
    peor = max((p for _, p in armados_falsos), default=0.0)
    if armados_falsos:
        if peor <= 2:
            print(f"  [OK]      El candado no se arma solo (peor caso {peor:.0f}%).")
            print("            Sirve como interruptor de hombre muerto.")
        else:
            print(f"  [AVISO]   Se armo solo en el {peor:.0f}% de los fotogramas sin candado.")
            print("            Hace falta exigir N fotogramas seguidos antes de armar.")
    armado_ok = [
        sum(1 for m in mu if m[0]) / len(mu) * 100
        for con, _, _, mu in resultados if con and mu
    ]
    if armado_ok:
        print(f"  Con candado sostenido, armado el {statistics.mean(armado_ok):.0f}% "
              f"de los fotogramas (peor paso: {min(armado_ok):.0f}%).")
    if perdidas:
        peor_seg = min(p for _, p in perdidas)
        if peor_seg < 95:
            print(f"  [OJO]     En el peor paso solo el {peor_seg:.0f}% de los fotogramas")
            print("            traia las dos manos. Compara 'armado' con 'armado*':")
            print("            si armado* es alto, el candado clasifica bien y lo que")
            print("            falla es el SEGUIMIENTO perdiendo una mano. Eso en")
            print("            produccion abre el candado a mitad de la orden, asi que")
            print("            hara falta sostenerlo N fotogramas antes de darlo por")
            print("            abierto.")



# ---------------------------------------------------------------------
# El deslizamiento
# ---------------------------------------------------------------------
#
# Este modo es distinto a los otros dos guiones. `--guiado` y `--candado`
# puntúan al CLASIFICADOR: miran qué etiqueta sale en cada fotograma. Un
# deslizamiento no existe en un fotograma, así que aquí no se puntúa una
# etiqueta: se pone a correr el intérprete de verdad de KALIX y se mira si
# emite la intención.
#
# De ahí que importe `InterpreteDeGestos` y `manos_desde_resultado` en vez
# de reescribirlos. Una sonda con su propia copia de la lógica mide su
# copia y no el gesto -el mismo error contra el que avisa `_pellizco`-, y el
# fallo que trajo hasta aquí fue justo de los que solo aparecen cuando corre
# el código de verdad: `observar()` marcaba la mano abierta como llave del
# candado, y deslizar se hace con la mano ABIERTA.

#: Un paso por golpe, alternando lado. La mano vuelve sola al punto de
#: partida del siguiente, así que el viaje de vuelta no es tiempo muerto: es
#: el gesto siguiente. Eso además pone a prueba el antirrebote, que es el
#: otro sospechoso si una pestaña salta dos veces.
#: La ventana se crea con nombre para poder ponerla ENCIMA DE TODO. La
#: primera toma se perdio entera por esto: salio detras del editor, nadie vio
#: las instrucciones ni la cuenta atras, y los ocho golpes se midieron contra
#: una mano apoyada en el teclado. Una medida cuyo guion vive en la ventana no
#: puede fiar a quien tenga el foco que el sujeto lo lea.
TITULO_DESLIZ = "KALIX - guion del deslizamiento (ESC para abortar)"

GUION_DESLIZAMIENTO = [
    ("gesto_pestana_siguiente", "DESLIZA A LA DERECHA", [
        "Mano ABIERTA, palma a la camara: asi se desliza de verdad",
        "Empieza a tu IZQUIERDA, con la mano ENTERA dentro del cuadro",
        "Cuando diga MUEVE AHORA: cruza a la derecha de un golpe y PARA ahi",
        "Mueve la ACTORA; manten fija la palma que hace de LLAVE",
    ]),
    ("gesto_pestana_anterior", "DESLIZA A LA IZQUIERDA", [
        "Mano ABIERTA, palma a la camara",
        "Empieza a tu DERECHA, con la mano ENTERA dentro del cuadro",
        "Cuando diga MUEVE AHORA: cruza a la izquierda de un golpe y PARA ahi",
        "Mueve la ACTORA; manten fija la palma que hace de LLAVE",
    ]),
]


class _InterpreteConCuaderno(InterpreteDeGestos):
    """
    El intérprete de KALIX con un cuaderno al lado.

    No reimplementa nada: hereda del de verdad y solo anota qué muñeca entró
    y qué intención salió en cada fotograma.

    Consulta la mano actora elegida por el intérprete; no presupone orden.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.traza = []      # (instante, x de la muñeca; None si no hay mano)
        self.emitido = []    # (instante, intención)
        self.ultimo_deslizamiento = None

    def observar(self, manos, ahora):
        intenciones = super().observar(manos, ahora)
        idx = self.diagnostico.get("actor")
        muneca = manos[idx].muneca if idx is not None else None
        self.traza.append((ahora, muneca[0] if muneca else None))
        self.emitido.extend((ahora, i) for i in intenciones)
        if any(i.startswith("gesto_pestana_") for i in intenciones):
            self.ultimo_deslizamiento = ahora
        return intenciones

    def cuaderno_en_blanco(self):
        """Borra lo anotado SIN tocar el estado del intérprete."""
        self.traza.clear()
        self.emitido.clear()


def mayor_avance(traza, ventana, sentido=0):
    """
    El mayor desplazamiento que cabe en una ventana de `ventana` segundos.

    Es lo mismo que mira `_mirar_deslizamiento`: la x de ahora menos la del
    fotograma más viejo que todavía cabe en la ventana. La diferencia es que
    aquí se prueban todos los pares posibles, porque la pregunta no es
    "¿pasó del umbral?" sino "¿cuánto se movió la mano de verdad?", que es el
    número que falta para dejar de tener el umbral puesto a ojo.

    `sentido` filtra la dirección: +1 solo hacia la derecha, -1 solo hacia la
    izquierda, 0 la mayor excursión en cualquiera de las dos.

    Ese filtro no es un adorno. Sin él, la primera medición de verdad dio un
    golpe con avance -0,74 que había disparado `siguiente`, y no era una
    contradicción del intérprete: en los 3 s de medida caben el golpe Y la
    vuelta de la mano, y el máximo sin signo se quedaba con la vuelta. Medir
    el viaje de vuelta y llamarlo golpe es el mismo error de protocolo que
    ya se cometió tres veces en esta ruta, esta vez dentro de la sonda.

    Devuelve el desplazamiento con signo: positivo hacia la derecha.
    """
    puntos = [(t, x) for t, x in traza if x is not None]
    mejor = 0.0
    for i, (t0, x0) in enumerate(puntos):
        for t1, x1 in puntos[i + 1:]:
            if t1 - t0 > ventana:
                break
            avance = x1 - x0
            if sentido and avance * sentido <= 0:
                continue
            if abs(avance) > abs(mejor):
                mejor = avance
    return mejor


def _dibujar_mano(marco, mano, rol=None):
    """Pinta una `Mano` del intérprete con el dibujante de la sonda."""
    alto, ancho = marco.shape[:2]
    pts = [(int(x * ancho), int(y * alto)) for x, y in mano.puntos]
    etiqueta = "%s %.2f" % (mano.gesto, mano.confianza)
    if rol:
        etiqueta = "%s: %s" % (rol, etiqueta)
    dibujar(marco, pts, etiqueta, mano.pellizco or 0.0, mano.lado)


def _dibujar_pareja(marco, manos, diagnostico):
    for n, mano in enumerate(manos):
        rol = ("LLAVE" if n == diagnostico.get("llave") else
               "ACTORA" if n == diagnostico.get("actor") else "SIN ASIGNAR")
        _dibujar_mano(marco, mano, rol)


class InicioDeDeslizamiento:
    """Espera tres lecturas de la actora en INICIO antes de dar el aviso.

    Solo controla el guion; el intérprete continúa observando y registrando
    durante la colocación. Una vez iniciada, la medida usa tiempo real.
    """

    def __init__(self, ahora, prepara, inicio_x, espera_maxima=90., final_x=None):
        self.desde = ahora
        self.prepara = prepara
        self.inicio_x = inicio_x
        self.espera_maxima = espera_maxima
        self.en_inicio = 0
        self.t_medida = None
        self.final_x = final_x
        self.t_regreso = None

    def actualizar(self, ahora, actora_x, habilitado, disponible=True):
        if self.t_medida is not None:
            if (self.final_x is not None and self.t_regreso is None and habilitado
                    and actora_x is not None and abs(actora_x - self.final_x) <= .07):
                self.t_regreso = ahora
            return
        cerca = (habilitado and disponible and actora_x is not None
                 and abs(actora_x - self.inicio_x) <= .07)
        self.en_inicio = self.en_inicio + 1 if cerca else 0
        if ahora - self.desde >= self.prepara and self.en_inicio >= 3:
            self.t_medida = ahora

    def agotado(self, ahora):
        return self.t_medida is None and ahora - self.desde >= self.prepara + self.espera_maxima

    def terminado(self, ahora, mide):
        desde = self.t_regreso if self.t_regreso is not None else self.t_medida
        return desde is not None and ahora - desde >= mide

    def fase(self, ahora):
        # La lectura que alcanza FINAL precede a mostrar el aviso. Una
        # intención de esa lectura pertenece todavía al golpe de ida.
        if self.t_medida is None or ahora < self.t_medida:
            return "vuelta"
        if self.t_regreso is not None and ahora > self.t_regreso:
            return "regreso"
        return "medida"


def ejecutar_deslizamiento(camara, repeticiones=4, prepara=3.0, mide=3.0,
                           fps=15, arranque=12.0, guardar=None, con_candado=False,
                           con_regreso=False, colocar_sin_permiso=False):
    """
    Mide los dos deslizamientos con el intérprete de verdad en marcha.

    Los 15 fps no son un detalle de la sonda: es la cadencia a la que corre
    el bucle de gestos en KALIX, y la ventana del deslizamiento se llena de
    muestras a esa cadencia. Medir a 30 daría el doble de puntos en la misma
    ventana y un gesto más fácil de disparar del que se va a tener.

    El fotograma se lee a la velocidad de la cámara y solo se infiere cada
    66 ms. Leer a 15 dejaría fotogramas viejos en el búfer de DirectShow, y
    en un gesto rápido eso no es latencia: es la traza del movimiento contada
    con relojes que no van.

    Antes del primer golpe hay una cuenta atrás larga con la ventana ya
    abierta. No es cortesía: el primer intento se midió entero sin que nadie
    supiera que había empezado, y salió una tabla de ceros que no significaba
    nada.

    El intérprete NO se reinicia entre pasos, a propósito. Su antirrebote
    tiene que sobrevivir a la vuelta de la mano igual que en uso real, así
    que lo que dispare mientras vuelves cuenta y sale en su propia columna.
    """
    de_fabrica = InterpreteDeGestos()
    umbral = de_fabrica.desplazamiento_minimo
    ventana = de_fabrica.ventana_deslizamiento

    detector, procesar, _ = crear_detector(usar_gestos=True, num_manos=2 if con_candado else 1)
    interprete = _InterpreteConCuaderno(exigir_candado=con_candado)
    try:
        cap = abrir_camara(camara)
    except Exception:
        detector.close()
        raise
    pasos = [p for _ in range(repeticiones) for p in GUION_DESLIZAMIENTO]
    resultados = []
    t_global = time.perf_counter()
    registro = RegistroDeGestos(interprete, t_global,
                               "deslizar_con_regreso" if con_regreso else "deslizar") if guardar else None

    print("\nGuion del deslizamiento: %d golpes, %d por lado."
          % (len(pasos), repeticiones))
    print("  %.0f s para colocarte y %.0f s de medida en cada uno."
          % (prepara, mide))
    print("  Umbral actual: %.2f de ancho de cuadro en %.1f s." % (umbral, ventana))
    print("  El pie de la ventana lleva el avance en vivo. ESC para abortar.\n")
    if con_candado:
        print("  Sosten una palma como llave. Presenta la otra mano semiabierta")
        print("  para asignarle la accion; despues puedes abrirla para deslizar.")
    if con_regreso:
        print("  Al llegar a FINAL, el aviso VUELVE AHORA pide regresar a INICIO.")
        print("  El regreso no pide otra accion: se cuentan intenciones adicionales.")
    if colocar_sin_permiso:
        print("  Para colocar: cierra LLAVE como puno, ACTORA a INICIO, abre LLAVE.")

    abortado = False
    ultima_inferencia = 0.0
    ultima_mano = None
    ultimas_manos = []
    periodo = 1.0 / max(fps, 1)
    try:
        cv2.namedWindow(TITULO_DESLIZ, cv2.WINDOW_AUTOSIZE)
        try:
            cv2.setWindowProperty(TITULO_DESLIZ, cv2.WND_PROP_TOPMOST, 1)
        except cv2.error:
            pass   # sin "siempre encima" se puede medir; sin ventana no.

        # La cuenta atras NO corre mientras no haya una mano en cuadro.
        #
        # Sin esto, una toma entera de ocho golpes se midio contra un
        # encuadre vacio: la camara entregaba fotogramas, MediaPipe no veia
        # ninguna mano, y el informe salio con ocho ceros que no significaban
        # nada. Una medida que necesita a alguien delante tiene que negarse a
        # empezar sin nadie delante, en vez de fabricar una tabla vacia.
        t_arranque = time.perf_counter()
        ultima_presencia = 0.0
        hay_mano = False
        while not abortado:
            resto = arranque - (time.perf_counter() - t_arranque)
            if resto <= 0 and hay_mano:
                break
            ok, marco = cap.read()
            if not ok:
                abortado = True
                break
            marco = cv2.flip(marco, 1)

            ahora = time.perf_counter()
            if ahora - ultima_presencia >= periodo:
                ultima_presencia = ahora
                res = procesar(_a_imagen_mp(marco),
                               int((ahora - t_global) * 1000))
                manos = manos_desde_resultado(res, (marco.shape[1], marco.shape[0]))
                ultimas_manos = manos
                salida = interprete.observar(manos, ahora)
                if registro:
                    registro.anotar(manos, ahora, salida, interprete.diagnostico,
                                    {"fase": "encuadre"})
                hay_mano = (interprete.diagnostico["habilitado"] if con_candado else bool(manos))
                idx = interprete.diagnostico["actor"]
                ultima_mano = manos[idx] if idx is not None else None
            if hay_mano and ultima_mano is not None:
                if con_candado:
                    _dibujar_pareja(marco, ultimas_manos, interprete.diagnostico)
                else:
                    _dibujar_mano(marco, ultima_mano)
            if not hay_mano:
                t_arranque = time.perf_counter()   # el reloj no avanza

            _cartel(marco, "COLOCATE" if hay_mano else (
                "NECESITO LLAVE Y ACTORA" if con_candado else "NO VEO NINGUNA MANO"), [
                "%d golpes, %d por lado, alternando derecha e izquierda"
                % (len(pasos), repeticiones),
                ("Una palma fija + otra mano de accion" if con_candado
                 else "Mano ABIERTA, palma a la camara, el brazo comodo"),
                ("Golpea; al ver VUELVE AHORA regresa rapido; LLAVE fija" if con_regreso else
                 "Cada paso dice hacia donde. Cruza cuando diga MUEVE AHORA"),
            ],
                "empieza en %3.1fs" % max(resto, 0.0) if hay_mano
                else "levanta la mano: no empiezo sin verla",
                (0, 200, 255) if hay_mano else (0, 80, 255))
            cv2.imshow(TITULO_DESLIZ, marco)
            if cv2.waitKey(1) & 0xFF == 27:
                abortado = True

        for indice, (esperada, titulo, ayudas) in enumerate(pasos, 1):
            if abortado:
                break
            interprete.cuaderno_en_blanco()
            sentido = 1 if esperada == "gesto_pestana_siguiente" else -1
            t_paso = time.perf_counter()
            inicio_x, final_x = ((.35, .75) if sentido > 0 else (.75, .35))
            inicio = InicioDeDeslizamiento(t_paso, prepara, inicio_x,
                                          final_x=final_x if con_regreso else None)
            t_medida = None
            ultima_mano = None
            while True:
                fase_t = time.perf_counter() - t_paso
                if inicio.terminado(time.perf_counter(), mide):
                    break
                if inicio.agotado(time.perf_counter()):
                    print("No se confirmo ACTORA en INICIO: guion abortado sin forzar la medida.")
                    abortado = True
                    break
                ok, marco = cap.read()
                if not ok:
                    abortado = True
                    break
                # Espejo: mover la mano a la derecha tiene que aumentar la x,
                # o deslizar a la derecha cambiaria a la pestana anterior. Lo
                # hace igual gestos_camara._a_imagen.
                marco = cv2.flip(marco, 1)

                ahora = time.perf_counter()
                if ahora - ultima_inferencia >= periodo:
                    ultima_inferencia = ahora
                    res = procesar(_a_imagen_mp(marco),
                                   int((ahora - t_global) * 1000))
                    manos = manos_desde_resultado(res, (marco.shape[1], marco.shape[0]))
                    ultimas_manos = manos
                    salida = interprete.observar(manos, ahora)
                    idx = interprete.diagnostico["actor"]
                    ultima_mano = manos[idx] if idx is not None else None
                    inicio.actualizar(ahora, ultima_mano.muneca[0] if ultima_mano else None,
                                      interprete.diagnostico["habilitado"],
                                      interprete.ultimo_deslizamiento is None or
                                      ahora >= interprete.ultimo_deslizamiento +
                                      interprete.reposo_deslizamiento)
                    t_medida = inicio.t_medida
                    if registro:
                        registro.anotar(manos, ahora, salida, interprete.diagnostico,
                                        {"paso": indice, "esperada": esperada,
                                         "fase": inicio.fase(ahora),
                                         "protocolo": "golpe_y_regreso" if con_regreso else "mantener_final",
                                         "colocar_sin_permiso": colocar_sin_permiso})

                if con_candado:
                    _dibujar_pareja(marco, ultimas_manos, interprete.diagnostico)
                elif ultima_mano is not None:
                    _dibujar_mano(marco, ultima_mano)

                midiendo = t_medida is not None

                # Solo cuenta el sentido que pide el paso: el pie no puede
                # ponerse verde porque la mano vuelva.
                vivo = mayor_avance(interprete.traza[-int(fps * ventana) - 2:],
                                    ventana, sentido)
                if midiendo:
                    desde = inicio.t_regreso if inicio.t_regreso is not None else t_medida
                    pie = ("%s %3.1fs   avance %+.2f / %.2f"
                           % ("VUELVE AHORA A INICIO" if inicio.t_regreso is not None else "MUEVE AHORA",
                              max(0., mide - (ahora - desde)), vivo, umbral))
                    color = (0, 255, 0)
                    if con_candado and not interprete.diagnostico.get("habilitado", False):
                        pie = "NO VEO LLAVE Y ACTORA: manten ambas manos dentro"
                        color = (0, 80, 255)
                else:
                    pie = ("ACTORA a INICIO; espera... %3.1fs" % (prepara - fase_t)
                           if fase_t < prepara else
                           "ESPERANDO ACTORA EN INICIO Y PAREJA VISIBLE")
                    color = (0, 200, 255)
                alto, ancho = marco.shape[:2]
                for rol, texto, tono in (("llave", "LLAVE: QUIETA", (0, 200, 255)),
                                         ("actor", "ACTORA: MUEVE ESTA", (0, 255, 0))):
                    n = interprete.diagnostico.get(rol)
                    if n is not None:
                        x, y = ultimas_manos[n].muneca
                        px, py = int(x * ancho), int(y * alto)
                        cv2.circle(marco, (px, py), 14, tono, 3)
                        cv2.putText(marco, texto,
                                    (max(5, min(px - 65, ancho - 190)),
                                     max(160, min(py + 24, alto - 42))),
                                    cv2.FONT_HERSHEY_SIMPLEX, .5, tono, 2)
                for x, etiqueta, tono in ((inicio_x, "INICIO", (0, 200, 255)),
                                          (final_x, "FINAL", (0, 255, 0))):
                    px = int(x * ancho)
                    cv2.line(marco, (px, 145), (px, alto - 38), tono, 2)
                    cv2.putText(marco, etiqueta, (px - 25, 140),
                                cv2.FONT_HERSHEY_SIMPLEX, .5, tono, 1)
                titulo_visible = ("VUELVE AHORA A INICIO" if inicio.t_regreso is not None else
                                  titulo if midiendo else "PREPARA: ESPERA AL VERDE")
                ayudas_visibles = [
                    "Mueve toda la MUNECA de la ACTORA desde INICIO hasta FINAL",
                    "ACTORA abierta; LLAVE arriba a la izquierda, fuera del recorrido",
                    "Haz UN golpe rapido cuando el pie diga MUEVE AHORA",
                    ("Al ver VUELVE AHORA, regresa rapido; no bajes la LLAVE" if con_regreso else
                     "MANTEN la muneca en FINAL hasta el siguiente paso"),
                ]
                if inicio.t_regreso is not None:
                    ayudas_visibles = [
                        "REGRESA YA con la ACTORA: desde FINAL hacia INICIO",
                        "La LLAVE se mantiene fija y abierta",
                        "Este regreso NO pide otra accion",
                        "No esperes al siguiente paso",
                    ]
                    color = (255, 150, 255) if interprete.diagnostico.get("habilitado") else (0, 80, 255)
                    cv2.arrowedLine(marco, (int(final_x*ancho), 175),
                                    (int(inicio_x*ancho), 175), color, 5, tipLength=.15)
                elif not midiendo and colocar_sin_permiso:
                    titulo_visible = "COLOCA CON LLAVE CERRADA"
                    ayudas_visibles = [
                        "1. Cierra la LLAVE como un puno; ACTORA abierta",
                        "2. Coloca la muneca ACTORA en INICIO",
                        "3. Abre la LLAVE y espera MUEVE AHORA",
                        "Mantener LLAVE abierta al colocar puede emitir acciones",
                    ]
                    if (interprete.diagnostico.get("habilitado") and ultima_mano is not None
                            and abs(ultima_mano.muneca[0] - inicio_x) <= .07):
                        pie = "ACTORA QUIETA: ESPERA MUEVE AHORA %3.1fs" % max(0., prepara - fase_t)
                    else:
                        pie = "CIERRA LLAVE -> ACTORA A INICIO -> ABRE LLAVE"
                _cartel(marco, "[%d/%d] %s" % (indice, len(pasos), titulo_visible),
                        ayudas_visibles, pie, color)
                cv2.imshow(TITULO_DESLIZ, marco)
                if cv2.waitKey(1) & 0xFF == 27:
                    abortado = True
                    break
            if abortado:
                break

            corte = t_medida if t_medida is not None else time.perf_counter()
            traza_medida = [(t, x) for t, x in interprete.traza if t >= corte]
            con_mano = sum(1 for _, x in traza_medida if x is not None)
            resultados.append({
                "esperada": esperada,
                "titulo": titulo,
                # El golpe y la vuelta, por separado. Juntos en un solo
                # maximo se confunden, y esa confusion ya invalido una tabla.
                "avance": mayor_avance(traza_medida, ventana, sentido),
                "vuelta": mayor_avance(traza_medida, ventana, -sentido),
                "cobertura": (100.0 * con_mano / len(traza_medida)) if traza_medida else 0.0,
                "muestras": len(traza_medida),
                "disparos": [i for t, i in interprete.emitido if t >= corte],
                "en_la_vuelta": [i for t, i in interprete.emitido if t < corte],
                "aviso_regreso": (inicio.t_regreso - t_global
                                  if inicio.t_regreso is not None else None),
                "disparos_regreso": [i for t, i in interprete.emitido
                                     if inicio.t_regreso is not None and t > inicio.t_regreso],
                "avance_regreso": mayor_avance(
                    [(t, x) for t, x in interprete.traza
                     if inicio.t_regreso is not None and t >= inicio.t_regreso], ventana, -sentido),
                "eventos": [{"t": t - t_global, "intencion": i,
                             "fase": inicio.fase(t)}
                            for t, i in interprete.emitido],
                # La traza en crudo. Una toma en vivo cuesta un minuto de
                # alguien; volver a analizarla no deberia costar otra.
                "traza": [(round(ts - corte, 3), x) for ts, x in traza_medida],
            })
            r = resultados[-1]
            print("  [%d/%d] %-22s golpe %+.2f  vuelta %+.2f  %s"
                  % (indice, len(pasos), titulo, r["avance"], r["vuelta"],
                     r["disparos"] or "nada"))
    except KeyboardInterrupt:
        print("\n(interrumpido)")
    finally:
        cap.release()
        cv2.destroyAllWindows()
        detector.close()

    if registro:
        registro.guardar(guardar, umbral=umbral, ventana=ventana, fps=fps,
                         pasos=resultados, abortado=abortado, con_regreso=con_regreso,
                         colocar_sin_permiso=colocar_sin_permiso)
        print("Toma completa guardada en %s" % guardar)
    if abortado:
        print("\nAbortado: no hay informe con el guion a medias.")
        return
    informe_deslizamiento(resultados, umbral, ventana)
    if con_regreso:
        for n, r in enumerate(resultados, 1):
            print("  Regreso %d: aviso %s, avance %+.2f, intenciones %s" % (
                n, "emitido" if r["aviso_regreso"] is not None else "NO emitido",
                r["avance_regreso"], r["disparos_regreso"] or "ninguna"))
        no_observados = sum(r["aviso_regreso"] is None or abs(r["avance_regreso"]) < .1
                            for r in resultados)
        if no_observados:
            print("  %d regreso(s) sin recorrido observable: no validan ida y vuelta." % no_observados)


def _veredicto(r):
    """Qué pasó en un golpe: ok, opuesto, doble o nada."""
    disparos = r["disparos"]
    deslices = [d for d in disparos if d.startswith("gesto_pestana_")]
    otros = [d for d in disparos if not d.startswith("gesto_pestana_")]
    sobrante = "+".join(o.replace("gesto_", "") for o in otros)
    if not deslices:
        return "nada", sobrante or "-"
    if len(deslices) > 1:
        return "doble", "x%d" % len(deslices)
    if deslices[0] != r["esperada"]:
        return "opuesto", sobrante or "al reves"
    return "ok", sobrante or "ok"


def informe_deslizamiento(resultados, umbral, ventana):
    """
    Dos preguntas en una tabla: si el gesto sale, y cuánto se movió la mano.

    Van juntas porque separadas engañan. Un 100% de aciertos con un avance
    justo por encima del umbral no es un gesto que funcione: es uno que
    funciona hoy y falla el día que se haga con menos ganas.
    """
    if not resultados:
        return
    print("\n" + "=" * 74)
    print("  %-26s%7s%8s%8s%7s   resultado"
          % ("paso", "manos", "golpe", "vuelta", "umbral"))
    print("  " + "-" * 70)

    cuenta = {"ok": 0, "nada": 0, "opuesto": 0, "doble": 0}
    for i, r in enumerate(resultados, 1):
        clase, detalle = _veredicto(r)
        cuenta[clase] += 1
        marca = {"ok": "OK  ", "nada": "--  ", "opuesto": "!!  ", "doble": "!!  "}[clase]
        cola = "" if clase == "ok" else " (%s)" % clase
        print("  %2d %-23s%6.0f%%%+8.2f%+8.2f%7.2f   %s%s%s"
              % (i, r["titulo"], r["cobertura"], r["avance"], r["vuelta"],
                 umbral, marca, detalle, cola))

    total = len(resultados)
    avances = [abs(r["avance"]) for r in resultados]
    vueltas = [i for r in resultados for i in r["en_la_vuelta"]]
    # Golpes cuya VUELTA cabe en la misma medida pasando del umbral: son los
    # que pueden disparar el gesto contrario sin que nadie lo pida.
    vuelven = [r for r in resultados if abs(r["vuelta"]) >= umbral]

    print("\n  " + "-" * 70)
    print("  Aciertos: %d/%d    sin disparo: %d    al reves: %d    doble: %d"
          % (cuenta["ok"], total, cuenta["nada"], cuenta["opuesto"], cuenta["doble"]))
    print("  El golpe, en el sentido pedido: minimo %.2f  mediana %.2f  maximo %.2f"
          % (min(avances), statistics.median(avances), max(avances)))
    if vuelven:
        print("  La mano volvio pasando del umbral en %d de %d golpes: la vuelta"
              % (len(vuelven), total))
        print("  cabe dentro de la misma medida y puede disparar el gesto contrario.")
    print("  Umbral en vigor:        %.2f de ancho de cuadro en %.1f s"
          % (umbral, ventana))
    if vueltas:
        print("  Disparos durante la preparacion: %d (%s)"
              % (len(vueltas), ", ".join(sorted(set(vueltas)))))

    print("\n  Lectura")
    print("  " + "-" * 70)

    # Un golpe corto solo acusa al umbral si la mano estuvo en cuadro. Si se
    # perdio, el avance no mide el gesto y bajar el umbral hasta ahi seria
    # arreglar con un numero lo que falla en la deteccion.
    cortos = [r for r in resultados
              if _veredicto(r)[0] == "nada" and abs(r["avance"]) < umbral
              and r["cobertura"] >= 90]
    perdidas = [r for r in resultados
                if _veredicto(r)[0] == "nada" and r["cobertura"] < 90]
    # El sugerido sale SOLO de los golpes con la mano en cuadro. En uno
    # donde el seguimiento la perdio, el avance no mide el gesto: mide el
    # hueco, y bajar el umbral hasta ahi seria arreglar con un numero lo que
    # falla en la deteccion.
    # Un golpe con la mano en cuadro y casi sin recorrido en el sentido pedido
    # no es un umbral alto: es un golpe que no se dio. Contarlo como medida
    # arrastraria el umbral hacia abajo por un fallo de protocolo.
    no_dados = [r for r in resultados
                if r["cobertura"] >= 90 and abs(r["avance"]) < 0.10]
    fiables = [abs(r["avance"]) for r in resultados if r["cobertura"] >= 90]
    sugerido = max(0.05, min(fiables or avances) * 0.65)
    colados = [d for r in resultados for d in r["disparos"]
               if not d.startswith("gesto_pestana_")]

    if cuenta["ok"] == total:
        holgura = min(avances) - umbral
        print("  Los %d golpes dispararon la intencion correcta." % total)
        if holgura < 0.05:
            print("  [OJO]     Pero el golpe mas corto midio %.2f, a solo %.2f del"
                  % (min(avances), holgura))
            print("            umbral. Repite con mas muestras antes de darlo por bueno.")
            print("            Si se cambia sensibilidad, compara tambien el silencio")
            print("            y los movimientos de colocacion con la misma regla.")
        else:
            print("  El golpe mas corto midio %.2f contra un umbral de %.2f: %.2f de"
                  % (min(avances), umbral, holgura))
            print("  margen. El numero puede quedarse donde esta.")
    elif cuenta["nada"]:
        if perdidas:
            print("  [OJO]     %d golpe(s) sin disparo llegaron con menos del 90%% de"
                  % len(perdidas))
            print("            fotogramas con mano. Eso no es el umbral: es el")
            print("            SEGUIMIENTO perdiendo la mano. Repite con mas luz o mas")
            print("            despacio antes de tocar ningun numero.")
        if no_dados:
            print("  [OJO]     %d golpe(s) con la mano en cuadro apenas se movieron en"
                  % len(no_dados))
            print("            el sentido pedido (menos de 0.10). Eso no es un umbral")
            print("            alto: es un golpe que no llego a darse. Repite la toma")
            print("            antes de mover ningun numero.")
        if cortos and not no_dados:
            print("  %d golpe(s) se quedaron cortos: la mano se movio menos de %.2f."
                  % (len(cortos), umbral))
            print("  El umbral es lo que sobra, no el gesto.")
            print("  Sugerido: desplazamiento_minimo=%.2f en gestos_engine.py" % sugerido)
            print("  Comprueba luego la prueba del silencio: bajarlo acerca el gesto a")
            print("  lo que hace la mano al gesticular hablando.")
        if not cortos and not perdidas:
            print("  Hubo golpes sin disparo con avance de sobra y la mano en cuadro.")
            print("  El umbral no es el culpable: mira el reposo -si el golpe cayo")
            print("  dentro de los %.1f s posteriores al anterior, se descarto a"
                  % InterpreteDeGestos().reposo_deslizamiento)
            print("  proposito-.")
    if cuenta["doble"]:
        print("  [OJO]     %d golpe(s) dispararon DOS veces. En un navegador eso son"
              % cuenta["doble"])
        print("            dos pestanas de un solo gesto. Sube reposo_deslizamiento.")
    if cuenta["opuesto"]:
        print("  [OJO]     %d golpe(s) dispararon la direccion CONTRARIA. O el espejo"
              % cuenta["opuesto"])
        print("            esta al reves, o se conto el viaje de vuelta.")
    if colados:
        print("  [OJO]     Durante los golpes se colaron %d intencion(es) que no son"
              % len(colados))
        print("            deslizamiento: %s." % ", ".join(sorted(set(colados))))
        print("            La mano va ABIERTA, asi que un clic ahi es un pellizco")
        print("            fantasma y no un gesto.")
    if vueltas:
        print("  [OJO]     La preparacion conto %d intencion(es). Esta fase incluye"
              % len(vueltas))
        print("            colocarte y volver la mano; el registro permite distinguirlas.")
        print("            No son aciertos del golpe pedido: hay que revisar esos eventos.")



# ---------------------------------------------------------------------
# El silencio
# ---------------------------------------------------------------------
#
# Los otros tres guiones preguntan "¿sale el gesto cuando lo hago?". Este
# pregunta la contraria, que es la que decide si esto se puede dejar
# encendido: **¿sale el gesto cuando NO lo hago?**
#
# El riesgo real de un control por gestos no es que uno no se reconozca: es
# que se reconozca uno que nadie hizo. Se gesticula al hablar, al leer y al
# pensar, y un clic en el sitio equivocado puede ser destructivo.
#
# Aquí no hay guion que seguir, y eso NO significa que no haya protocolo.
# Significa que el protocolo es el contrario: vivir delante del ordenador
# sin hacerle caso a la cámara. Lo que sí hace falta es poder interpretar
# cada disparo después, así que de cada uno se guarda qué estaba haciendo la
# mano -pose, confianza, pellizco, muñeca y cuánto se había desplazado-. Sin
# eso, un falso positivo y un gesto hecho sin querer vuelven a ser el mismo
# dato, que es el error que esta ruta ya ha cometido cuatro veces.

#: Cada cuánto se recuerda por consola que la medida sigue viva.
LATIDO_SILENCIO = 30.0


def _retrato(manos, traza, ahora, ventana, idx_actor=0):
    """
    Qué estaba haciendo la mano en el instante de un disparo.

    Es lo que convierte "saltó algo" en un dato accionable: con la pose, el
    pellizco y el desplazamiento reciente se distingue de un vistazo un
    pellizco fantasma de una deriva del brazo que cruzó el umbral.
    """
    actora = manos[idx_actor] if manos and idx_actor is not None else None
    return {
        "manos": len(manos),
        "gesto": actora.gesto if actora else None,
        "confianza": round(actora.confianza, 2) if actora else 0.0,
        "pellizco": (round(actora.pellizco, 2)
                     if actora and actora.pellizco is not None else None),
        "muneca_x": round(actora.muneca[0], 3) if actora and actora.muneca else None,
        "avance": round(mayor_avance(list(traza), ventana), 2),
    }


def ejecutar_silencio(camara, minutos=5.0, fps=15, con_candado=False,
                      guardar=None, espera_encuadre=300.0):
    """
    Cuenta lo que se dispara solo mientras nadie le habla a la cámara.

    Sin ventana a propósito. Las otras medidas ponen el guion en el
    fotograma porque hay que seguirlo; aquí mirar la cámara cambiaría justo
    lo que se quiere medir, que es cómo se mueven las manos cuando uno se ha
    olvidado de que hay una cámara.

    Eso deja un agujero que hay que tapar antes de empezar: sin ventana, un
    encuadre mal apuntado da cero disparos y parece un resultado excelente.
    Ya pasó una vez -una toma entera contra un cuadro vacío-, así que esto
    no arranca hasta ver una mano, y el informe dice en qué porcentaje del
    tiempo hubo alguna. Un cero con la cámara mirando a la pared no es un
    cero.

    No pulsa ninguna tecla ni despacha nada: habla directamente con el
    intérprete, que solo devuelve nombres.
    """
    de_fabrica = InterpreteDeGestos()
    ventana = de_fabrica.ventana_deslizamiento

    detector, procesar, _ = crear_detector(usar_gestos=True, num_manos=2)
    interprete = InterpreteDeGestos(exigir_candado=con_candado)
    try:
        cap = abrir_camara(camara)
    except Exception:
        detector.close()
        raise
    traza = deque()
    disparos = []
    con_mano = 0
    total = 0
    t_global = time.perf_counter()

    modo = "CON candado" if con_candado else "sin candado"
    print("")
    print("Medida del silencio, %s, %.0f minutos." % (modo, minutos))
    print("  Trabaja, habla y gesticula como cualquier otro rato.")
    print("  NO le hagas gestos a la camara y NO la mires: eso es la medida.")
    print("  Ctrl+C corta y saca el informe con lo que lleve.")
    print("")
    print("  Antes de empezar: ensename una mano un momento, para saber que el")
    print("  encuadre te coge. Un cero con la camara mirando a la pared no es un cero.")

    encuadre_listo = False
    try:
        t_espera = time.perf_counter()
        ultimo_aviso = t_espera
        while True:
            if time.perf_counter() - t_espera > espera_encuadre:
                print("")
                print("[FALLO] No he visto ninguna mano en %.0f s. Sin confirmar el"
                      % espera_encuadre)
                print("        encuadre, la medida no valdria nada: la abandono.")
                return
            ok, marco = cap.read()
            if not ok:
                print("[FALLO] La camara dejo de dar imagen antes de confirmar el encuadre.")
                return
            ahora = time.perf_counter()
            res = procesar(_a_imagen_mp(cv2.flip(marco, 1)),
                           int((ahora - t_global) * 1000))
            if manos_desde_resultado(res, (marco.shape[1], marco.shape[0])):
                break
            if ahora - ultimo_aviso >= 20.0:
                ultimo_aviso = ahora
                print("  ... sigo sin ver ninguna mano. Ensename una y arranco.")
            time.sleep(1.0 / max(fps, 1))
        # Y ahora se espera a que la mano SE VAYA. La medida arrancaba con la
        # mano todavia levantada de confirmar el encuadre, o sea con el candado
        # ya armado, y la primera toma con candado registro un disparo en el
        # segundo 0 por eso. Confirmar que la camara te ve no puede ser parte
        # de lo que se mide.
        print("  Te veo. Baja la mano y arranco.")
        libres = 0
        while libres < fps:
            if time.perf_counter() - t_espera > espera_encuadre:
                print("[FALLO] No se completo la preparacion dentro del tiempo disponible.")
                return
            ok, marco = cap.read()
            if not ok:
                print("[FALLO] La camara dejo de dar imagen durante la preparacion.")
                return
            ahora = time.perf_counter()
            res = procesar(_a_imagen_mp(cv2.flip(marco, 1)),
                           int((ahora - t_global) * 1000))
            libres = libres + 1 if not manos_desde_resultado(
                res, (marco.shape[1], marco.shape[0])) else 0
            time.sleep(1.0 / max(fps, 1))
        print("  Empieza la medida: olvidate de la camara.")
        print("")
        encuadre_listo = True
    except KeyboardInterrupt:
        print("")
        print("(interrumpido antes de empezar)")
        return
    finally:
        if not encuadre_listo:
            cap.release()
            detector.close()

    t_inicio = time.perf_counter()
    registro = RegistroDeGestos(interprete, t_inicio, "silencio") if guardar else None
    duracion = minutos * 60.0
    ultimo_latido = t_inicio
    ultima_inferencia = 0.0
    periodo = 1.0 / max(fps, 1)
    motivo_fin = "tiempo_completado"
    try:
        while True:
            transcurrido = time.perf_counter() - t_inicio
            if transcurrido >= duracion:
                break
            ok, marco = cap.read()
            if not ok:
                motivo_fin = "camara_sin_imagen"
                break
            ahora = time.perf_counter()
            if ahora - ultimo_latido >= LATIDO_SILENCIO:
                ultimo_latido = ahora
                print("  ... %s  %d disparo(s), manos en cuadro el %.0f%% del tiempo"
                      % (_reloj(transcurrido), len(disparos),
                         100.0 * con_mano / max(total, 1)))
            if ahora - ultima_inferencia < periodo:
                continue
            ultima_inferencia = ahora

            res = procesar(_a_imagen_mp(cv2.flip(marco, 1)),
                           int((ahora - t_global) * 1000))
            manos = manos_desde_resultado(res, (marco.shape[1], marco.shape[0]))
            salida = interprete.observar(manos, ahora)
            diagnostico = interprete.diagnostico
            idx = diagnostico["actor"]
            total += 1
            if manos:
                con_mano += 1
            if idx is not None:
                traza.append((ahora, manos[idx].muneca[0] if manos[idx].muneca else None))
                while traza and traza[0][0] < ahora - ventana:
                    traza.popleft()
            else:
                traza.clear()

            if registro:
                registro.anotar(manos, ahora, salida, diagnostico)
            for intencion in salida:
                retrato = _retrato(manos, traza, ahora, ventana, idx_actor=idx)
                retrato["t"] = ahora - t_inicio
                retrato["intencion"] = intencion
                retrato["diagnostico"] = diagnostico
                idx = diagnostico["actor"]
                retrato["actor"] = (None if idx is None else {
                    "gesto": manos[idx].gesto, "confianza": manos[idx].confianza,
                    "pellizco": manos[idx].pellizco})
                disparos.append(retrato)
                print("  %s  %-24s %d mano(s)  %s %.2f  pellizco %s  avance %+.2f"
                      % (_reloj(transcurrido), intencion, retrato["manos"],
                         retrato["gesto"], retrato["confianza"],
                         "-" if retrato["pellizco"] is None else "%.2f" % retrato["pellizco"],
                         retrato["avance"]))

    except KeyboardInterrupt:
        motivo_fin = "interrumpido"
        print("")
        print("(cortado a mano)")
    finally:
        medido = time.perf_counter() - t_inicio
        cap.release()
        detector.close()

    if registro:
        registro.guardar(guardar, con_candado=con_candado, segundos=medido,
                         fotogramas=total, con_mano=con_mano, disparos=disparos,
                         motivo_fin=motivo_fin)
        print("")
        print("Toma guardada en %s" % guardar)

    informe_silencio(disparos, medido, total, con_mano, con_candado)


def _reloj(segundos):
    return "%d:%02d" % (int(segundos) // 60, int(segundos) % 60)


def informe_silencio(disparos, medido, total, con_mano, con_candado):
    """
    Falsos positivos por hora, y de qué gesto sale cada uno.

    La cobertura va arriba del todo y no en una nota al pie: es la que dice
    si el cero significa algo. Un cero con las manos fuera de cuadro el 90%
    del tiempo no mide el candado, mide el encuadre.
    """
    if not total:
        print("")
        print("No llego ni un fotograma: no hay informe.")
        return
    cobertura = 100.0 * con_mano / total
    por_hora = len(disparos) * 3600.0 / max(medido, 1.0)
    # El rato en que de verdad habia algo que confundir. Es el denominador
    # honrado: en el resto del tiempo el sistema no podia equivocarse aunque
    # quisiera, y meterlo en la cuenta diluye el numero hacia abajo.
    expuesto = con_mano / max(total / max(medido, 1.0), 0.001)
    por_minuto_expuesto = len(disparos) * 60.0 / max(expuesto, 1.0)

    print("")
    print("=" * 74)
    print("  Medida del silencio, %s" % ("CON candado" if con_candado else "sin candado"))
    print("  " + "-" * 70)
    print("  Duracion:            %s (%d fotogramas a ~%.0f fps)"
          % (_reloj(medido), total, total / max(medido, 1.0)))
    print("  Mano en cuadro:      %.0f s de %.0f (%.0f%%)"
          % (expuesto, medido, cobertura))
    print("  Disparos:            %d" % len(disparos))
    print("  Falsos por hora:     %.1f" % por_hora)
    print("  Por minuto de mano:  %.1f" % por_minuto_expuesto)

    if disparos:
        print("")
        print("  %-26s%8s   de que" % ("intencion", "veces"))
        print("  " + "-" * 70)
        cuenta = {}
        for d in disparos:
            cuenta[d["intencion"]] = cuenta.get(d["intencion"], 0) + 1
        for intencion in sorted(cuenta, key=lambda k: -cuenta[k]):
            muestras = [d for d in disparos if d["intencion"] == intencion]
            if intencion == "gesto_clic":
                pellizcos = [d["pellizco"] for d in muestras if d["pellizco"] is not None]
                de_que = ("pellizco %.2f a %.2f" % (min(pellizcos), max(pellizcos))
                          if pellizcos else "sin lectura")
            elif intencion.startswith("gesto_pestana_"):
                avances = [abs(d["avance"]) for d in muestras]
                de_que = "avance %.2f a %.2f" % (min(avances), max(avances))
            else:
                confianzas = [d["confianza"] for d in muestras]
                de_que = "confianza %.2f a %.2f" % (min(confianzas), max(confianzas))
            print("  %-26s%8d   %s" % (intencion, cuenta[intencion], de_que))

    print("")
    print("  Lectura")
    print("  " + "-" * 70)

    # La poca exposicion solo invalida un CERO. Con disparos encima de la mesa
    # no debilita el resultado: lo agrava, porque el mismo numero sale de menos
    # tiempo. La primera version avisaba en los dos casos y mandaba repetir una
    # medida que ya estaba decidida.
    if cobertura < 40 and not disparos:
        print("  [OJO]     Solo hubo manos en cuadro el %.0f%% del tiempo. Un cero con"
              % cobertura)
        print("            tan poca exposicion dice mas del encuadre que de los gestos:")
        print("            en el resto del rato no habia nada que confundir. Repite con")
        print("            las manos donde la camara las vea.")
    elif cobertura < 40 and disparos:
        print("  Ojo al denominador, y no en contra: solo hubo manos en cuadro el %.0f%%"
              % cobertura)
        print("  del tiempo, asi que estos %d disparos salieron de %.0f s de mano visible,"
              % (len(disparos), expuesto))
        print("  no de %.0f. La poca exposicion no rebaja el resultado, lo empeora."
              % medido)

    if not disparos:
        if con_candado:
            print("  Cero disparos con el candado puesto, que es lo que la Fase 3 exige.")
            print("  Solo significa algo comparado con la misma medida SIN candado: si")
            print("  aquella tambien dio cero, el candado no ha demostrado nada todavia.")
        else:
            print("  Cero disparos sin candado. Es mejor de lo que la medida del")
            print("  deslizamiento hacia temer, pero deja la Fase 3 sin nada que")
            print("  mejorar: alarga la medida antes de darla por buena.")
    else:
        deslices = sum(1 for d in disparos if d["intencion"].startswith("gesto_pestana_"))
        clics = sum(1 for d in disparos if d["intencion"] == "gesto_clic")
        if con_candado:
            print("  [OJO]     El candado NO da cero: %d disparo(s). La Fase 3 exige cero"
                  % len(disparos))
            print("            exacto, asi que esto no esta cerrado.")
        else:
            print("  %d disparo(s) en %s de vida normal: %.1f a la hora."
                  % (len(disparos), _reloj(medido), por_hora))
            print("  Este es el numero contra el que hay que comparar la Fase 3.")
        if deslices:
            print("  %s del deslizamiento. Era el sospechoso: no tiene pose que lo"
                  % ("Uno vino" if deslices == 1 else "%d vinieron" % deslices))
            print("  distinga, es movimiento puro, y el brazo se mueve todo el rato.")
        if clics:
            print("  %s. Un clic falso es el peor de todos: cae donde este el raton"
                  % ("Uno fue un clic" if clics == 1 else "%d fueron clics" % clics))
            print("  y puede ser destructivo.")


def main():
    # La toma pasiva no tiene ventana: los avisos deben salir en directo
    # también cuando stdout está conectado a una pipe.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(line_buffering=True)
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--descargar", action="store_true", help="baja los modelos .task y sale")
    p.add_argument("--ventana", action="store_true", help="muestra la camara con la mano dibujada")
    p.add_argument("--medir", type=int, nargs="?", const=20, metavar="SEG",
                   help="mide N segundos sin ventana (por defecto 20)")
    p.add_argument("--gestos", action="store_true",
                   help="usa el clasificador de gestos ya entrenado")
    p.add_argument("--guiado", action="store_true",
                   help="te va pidiendo cada gesto y puntua uno por uno (lo mas fiable)")
    p.add_argument("--candado", action="store_true",
                   help="mide el interruptor de hombre muerto: una mano arma, la otra actua")
    p.add_argument("--deslizar", action="store_true",
                   help="mide los dos deslizamientos con el interprete de KALIX en marcha")
    p.add_argument("--repeticiones", type=int, default=4, metavar="N",
                   help="golpes por lado en --deslizar (por defecto 4)")
    p.add_argument("--arranque", type=float, default=12.0, metavar="SEG",
                   help="cuenta atras antes del primer golpe en --deslizar")
    p.add_argument("--guardar", metavar="RUTA",
                   help="escribe la toma en crudo de --deslizar o --silencio en un JSON")
    p.add_argument("--silencio", type=float, nargs="?", const=5.0, metavar="MIN",
                   help="cuenta lo que se dispara SOLO durante N minutos de vida normal")
    p.add_argument("--con-candado", action="store_true", dest="con_candado",
                   help="en --silencio o --deslizar, exige palma llave y otra mano de accion")
    p.add_argument("--con-regreso", action="store_true",
                   help="en --deslizar, pide volver enseguida a INICIO tras el golpe")
    p.add_argument("--colocar-sin-permiso", action="store_true",
                   help="en --deslizar --con-candado, pide cerrar LLAVE para colocar ACTORA")
    p.add_argument("--manos", type=int, default=1, metavar="N",
                   help="cuantas manos seguir a la vez (por defecto 1)")
    p.add_argument("--preparacion", type=float, default=None, metavar="SEG",
                   help="segundos para colocarte en cada paso (10 en --candado, 3 en --guiado)")
    p.add_argument("--camara", type=int, default=0, help="indice de la webcam (por defecto 0)")
    args = p.parse_args()
    if args.con_regreso and not args.deslizar:
        p.error("--con-regreso requiere --deslizar")
    if args.colocar_sin_permiso and not (args.deslizar and args.con_candado):
        p.error("--colocar-sin-permiso requiere --deslizar --con-candado")

    if args.descargar:
        descargar_modelos()
        return
    if args.guiado:
        ejecutar_guiado(args.camara,
                        **({"prepara": args.preparacion} if args.preparacion else {}))
        return
    if args.candado:
        ejecutar_candado(args.camara,
                         **({"prepara": args.preparacion} if args.preparacion else {}))
        return
    if args.silencio:
        ejecutar_silencio(args.camara, minutos=args.silencio,
                          con_candado=args.con_candado, guardar=args.guardar)
        return
    if args.deslizar:
        ejecutar_deslizamiento(args.camara, repeticiones=args.repeticiones,
                               arranque=args.arranque, guardar=args.guardar,
                               con_candado=args.con_candado,
                               con_regreso=args.con_regreso,
                               colocar_sin_permiso=args.colocar_sin_permiso,
                               **({"prepara": args.preparacion} if args.preparacion else {}))
        return
    if not args.ventana and args.medir is None:
        p.print_help()
        return
    ejecutar(segundos=args.medir, ventana=args.ventana,
             usar_gestos=args.gestos, camara=args.camara, num_manos=args.manos)


if __name__ == "__main__":
    main()
