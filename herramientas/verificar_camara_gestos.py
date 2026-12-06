"""Comprueba captura compartida real sin ejecutar intenciones ni guardar imágenes."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys
import threading
import time

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def verificar(camara):
    from gestos_camara import BucleDeGestos
    from gestos_engine import InterpreteDeGestos

    estados = []
    intenciones = Counter()
    bucle = None

    def comprobar(paso, consumidores, activa, fps=None):
        estado = {"paso": paso, "suscriptores": camara.suscriptores,
                  "camara_activa": camara.activa, "fps": camara.fps_objetivo,
                  "error": camara.error}
        estados.append(estado)
        print(json.dumps(estado, ensure_ascii=False), flush=True)
        if (estado["suscriptores"] != sorted(consumidores)
                or estado["camara_activa"] != activa or estado["error"]
                or (fps is not None and estado["fps"] != fps)):
            raise RuntimeError(f"Estado inesperado en {paso}")

    def crear_bucle():
        nuevo = BucleDeGestos(camara, lambda i: intenciones.update([i]),
                             interprete=InterpreteDeGestos(exigir_candado=True))
        # Conservar el objeto incluso si falla arrancar(), para detenerlo.
        return nuevo

    error = None
    try:
        camara.suscribir("verificacion_otro", fps=5)
        if camara.ultimo_fotograma(espera=8., antiguedad_maxima=2.) is None:
            raise RuntimeError(camara.error or "No llegó el primer fotograma")
        comprobar("otro_consumidor", ["verificacion_otro"], True, 5)
        bucle = crear_bucle()
        bucle.arrancar()
        comprobar("ambos_consumidores", ["gestos", "verificacion_otro"], True, 15)
        bucle.parar()
        if bucle.activo:
            raise RuntimeError("El bucle no terminó al apagar gestos")
        comprobar("gestos_apagados_otro_permanece", ["verificacion_otro"], True, 5)
        if camara.ultimo_fotograma(espera=1., antiguedad_maxima=2.) is None:
            raise RuntimeError("El otro consumidor perdió la captura")
        camara.cancelar("verificacion_otro")
        comprobar("ultimo_consumidor_sale", [], False)
        bucle = crear_bucle()
        bucle.arrancar()
        comprobar("gestos_reactivados", ["gestos"], True, 15)
        bucle.parar()
        if bucle.activo:
            raise RuntimeError("El bucle reactivado no terminó")
        comprobar("gestos_apagados_sin_otro", [], False)
    except Exception as fallo:
        error = str(fallo)
    finally:
        if bucle is not None:
            bucle.parar()
        camara.cancelar("verificacion_otro")
    return {"modo": "camara_compartida_real_sin_acciones", "estados": estados,
            "intenciones_solo_contadas": dict(intenciones), "error": error,
            "correcto": error is None and not camara.activa and not camara.suscriptores,
            "camara_activa_al_final": camara.activa,
            "suscriptores_al_final": camara.suscriptores}


def verificar_con_centinela(camara):
    """Usa el worker, detección facial y detector gestual reales; cuenta teclas."""
    from collections import defaultdict
    from types import SimpleNamespace
    from PyQt6.QtCore import QThread, Qt
    import cv2
    import kalix_neural
    from vision_engine import VisionEngine
    from gestos_camara import BucleDeGestos
    from gestos_engine import InterpreteDeGestos

    inicio = time.perf_counter()
    lock = threading.Lock()
    fase = "arranque"
    muestras = []
    conteos = defaultdict(lambda: Counter())
    eventos = []
    estados = []
    hilo = bucle = None
    vision = VisionEngine(precargar_ocr=False, camara=camara)
    nucleo = kalix_neural.NeuralThread.__new__(kalix_neural.NeuralThread)
    QThread.__init__(nucleo)
    nucleo.vision = vision
    nucleo.running = True
    nucleo.centinela_activo = False

    def evento(tipo, **datos):
        with lock:
            entrada = {"t": round(time.perf_counter() - inicio, 3),
                       "fase": fase, "evento": tipo, **datos}
            eventos.append(entrada)
        print(json.dumps(entrada, ensure_ascii=False), flush=True)

    nucleo.terminal_signal.connect(lambda texto: evento("aviso_centinela", texto=texto),
                                  Qt.ConnectionType.DirectConnection)
    nucleo._responder = lambda **datos: evento("respuesta_sin_voz", **datos)
    teclado_original = kalix_neural.pyautogui
    kalix_neural.pyautogui = SimpleNamespace(press=lambda tecla: evento("tecla_solo_contada", tecla=tecla))
    presencia_real = vision.check_presence

    def presencia():
        momento = time.perf_counter()
        presente = presencia_real()
        with lock:
            muestras.append({"fase": fase, "t": round(momento - inicio, 3),
                             "presente": presente,
                             "duracion_ms": round((time.perf_counter() - momento) * 1000, 2)})
        return presente

    vision.check_presence = presencia

    class InterpreteObservado(InterpreteDeGestos):
        def observar(self, manos, ahora):
            intenciones = super().observar(manos, ahora)
            with lock:
                conteos[fase]["inferencias"] += 1
                conteos[fase]["con_manos"] += bool(manos)
                conteos[fase]["con_permiso"] += bool(self.diagnostico.get("habilitado"))
            return intenciones

    def comenzar_centinela():
        nonlocal hilo
        nucleo.centinela_activo = True
        hilo = threading.Thread(target=nucleo._sentinel_worker, name="prueba-centinela")
        hilo.start()

    def detener_centinela():
        nucleo.centinela_activo = False
        if hilo:
            hilo.join(timeout=5.)
            if hilo.is_alive():
                raise RuntimeError("El worker del centinela no terminó")

    def crear_gestos():
        return BucleDeGestos(camara, lambda i: evento("intencion_solo_contada", intencion=i),
                             interprete=InterpreteObservado(exigir_candado=True))

    def detener_gestos():
        bucle.parar()
        evento("gestos_detenidos", hilo_activo=bucle.activo)
        if bucle.activo:
            raise RuntimeError("El hilo gestual no terminó al apagarlo")

    def medir(paso, esperados, duracion):
        nonlocal fase
        fase = paso
        evento("paso", segundos=duracion)
        limite_alta = time.perf_counter() + 3.
        while camara.suscriptores != sorted(esperados) and time.perf_counter() < limite_alta:
            time.sleep(.05)
        estado = {"paso": paso, "suscriptores": camara.suscriptores,
                  "camara_activa": camara.activa, "fps": camara.fps_objetivo}
        estados.append(estado)
        if estado["suscriptores"] != sorted(esperados) or not camara.activa:
            raise RuntimeError(f"Suscripción o cámara inesperada en {paso}")
        if camara.ultimo_fotograma(espera=8., antiguedad_maxima=2.) is None:
            raise RuntimeError(camara.error or "No llegó el primer fotograma")
        hasta = time.perf_counter() + duracion
        while time.perf_counter() < hasta:
            if camara.error or not camara.activa or (bucle is not None and bucle.error):
                raise RuntimeError(camara.error or (bucle.error if bucle else None) or "Captura terminada")
            marco = camara.ultimo_fotograma(espera=.1, antiguedad_maxima=2.)
            if marco is None:
                raise RuntimeError("No hay fotograma reciente")
            marco = cv2.flip(marco, 1)
            cv2.putText(marco, paso.replace("_", " "), (15, 32),
                        cv2.FONT_HERSHEY_SIMPLEX, .55, (0, 255, 0), 1)
            cv2.putText(marco, "CARA VISIBLE - no se ejecutan teclas", (15, 62),
                        cv2.FONT_HERSHEY_SIMPLEX, .55, (0, 255, 0), 1)
            cv2.imshow("KALIX - convivencia centinela/gestos (ESC salir)", marco)
            if cv2.waitKey(100) & 0xff == 27:
                raise RuntimeError("Prueba cerrada por el usuario")

    error = None
    try:
        comenzar_centinela()
        medir("centinela_solo", ["centinela"], 9.)
        bucle = crear_gestos()
        bucle.arrancar()
        medir("ambos_centinela_primero", ["centinela", "gestos"], 9.)
        detener_gestos()
        medir("centinela_tras_apagar_gestos", ["centinela"], 9.)
        detener_centinela()
        if camara.activa or camara.suscriptores:
            raise RuntimeError("El centinela no liberó la captura al salir último")
        bucle = crear_gestos()
        bucle.arrancar()
        medir("gestos_solos", ["gestos"], 3.)
        comenzar_centinela()
        medir("ambos_gestos_primero", ["centinela", "gestos"], 9.)
        detener_centinela()
        medir("gestos_tras_apagar_centinela", ["gestos"], 6.)
        detener_gestos()
    except Exception as fallo:
        error = str(fallo)
        evento("error", detalle=error)
    finally:
        nucleo.running = nucleo.centinela_activo = False
        if hilo:
            hilo.join(timeout=5.)
        if bucle:
            bucle.parar()
        vision.stop_camera()
        kalix_neural.pyautogui = teclado_original
        cv2.destroyAllWindows()
    fases_faciales = ("centinela_solo", "ambos_centinela_primero",
                      "centinela_tras_apagar_gestos", "ambos_gestos_primero")
    caras = {p: {"lecturas": sum(m["fase"] == p for m in muestras),
                  "presente": sum(m["fase"] == p and m["presente"] for m in muestras)}
             for p in fases_faciales}
    inferencias = {p: dict(c) for p, c in conteos.items()}
    return {"modo": "centinela_y_gestos_reales_sin_acciones",
            "estados": estados, "muestras_presencia": muestras, "presencia_por_fase": caras,
            "gestos_por_fase": inferencias, "eventos": eventos, "error": error,
            "correcto": error is None and not camara.activa and not camara.suscriptores
                        and not (hilo and hilo.is_alive()) and not (bucle and bucle.activo)
                        and all(c["presente"] > 0 for c in caras.values())
                        and inferencias.get("gestos_tras_apagar_centinela", {}).get("inferencias", 0) > 0,
            "camara_activa_al_final": camara.activa,
            "suscriptores_al_final": camara.suscriptores,
            "bucle_gestos_activo_al_final": bool(bucle and bucle.activo),
            "worker_centinela_activo_al_final": bool(hilo and hilo.is_alive())}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--guardar", type=Path, required=True)
    parser.add_argument("--centinela-real", action="store_true",
                        help="Comprueba detección facial y worker reales con gestos en ambos órdenes")
    args = parser.parse_args()
    from vision_engine import CamaraCompartida
    inicio = time.perf_counter()
    informe = (verificar_con_centinela(CamaraCompartida()) if args.centinela_real
               else verificar(CamaraCompartida()))
    informe["duracion"] = time.perf_counter() - inicio
    args.guardar.parent.mkdir(parents=True, exist_ok=True)
    args.guardar.write_text(json.dumps(informe, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(informe, ensure_ascii=False, indent=2), flush=True)
    return 0 if informe["correcto"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
