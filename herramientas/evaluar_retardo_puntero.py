"""Compara trayectorias sintéticas con una copia del filtro anterior, sin cámara."""
import argparse
import importlib.util
import json
import math
from pathlib import Path
import sys
import statistics
import threading
import time

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
from gestos_puntero import PunteroRelativo


def medir(clase, fps, tipo):
    filtro = clase(.30)
    filtro.observar((.5, .5), 0.)
    recorrido = 0.
    primero = None
    maximo = 0.
    for n in range(1, fps + 1):
        t = n / fps
        dy = (-.10 if tipo == "subida" else -.025 * min(1., t / .25)
              if tipo == "subida_pequena" else .0009 * math.sin(n * 2))
        delta = filtro.observar((.5, .5 + dy), t)
        if delta is not None:
            recorrido += delta[1] * 1080
        if primero is None and abs(recorrido) >= 1:
            primero = round(t * 1000, 1)
        maximo = max(maximo, abs(recorrido))
    return {"primer_pixel_ms": primero, "recorrido_y_px": round(recorrido, 2),
            "excursion_maxima_px": round(maximo, 2)}


def medir_cadencia():
    import numpy as np
    from types import SimpleNamespace
    from gestos_camara import BucleDeGestos
    marcas, terminado = [], threading.Event()

    class Camara:
        error = None

        def suscribir(self, *args, **kwargs):
            pass

        def cancelar(self, *args):
            pass

        def ultimo_fotograma(self, **kwargs):
            return np.zeros((8, 8, 3), np.uint8)

    class Detector:
        def recognize_for_video(self, imagen, ms):
            marcas.append(time.perf_counter())
            time.sleep(.030)
            if len(marcas) >= 12:
                terminado.set()
            return SimpleNamespace()

        def close(self):
            pass

    b = BucleDeGestos(Camara(), lambda _: None, fps=15, crear_detector=Detector)
    b._a_imagen = lambda marco: marco
    try:
        b.arrancar()
        if not terminado.wait(5):
            raise RuntimeError("La prueba de cadencia no terminó")
        intervalo = statistics.median(b - a for a, b in zip(marcas, marcas[1:]))
        return {"metodo": "Bucle real con cámara falsa y detector de 30 ms; excluye webcam y Qt.",
                "antes_teorico_fps": round(1 / (.030 + 1 / 15), 1),
                "despues_medido_fps": round((len(marcas) - 1) / (marcas[-1] - marcas[0]), 1),
                "intervalo_medido_ms": round(1000 * intervalo, 1)}
    finally:
        b.parar()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--antes", type=Path, default=RAIZ / "kalix_backups/evaluacion_puntero_2026-10-18/gestos_puntero_antes.py")
    parser.add_argument("--guardar", type=Path, required=True)
    args = parser.parse_args()
    spec = importlib.util.spec_from_file_location("puntero_antes", args.antes)
    antes = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(antes)
    informe = {"metodo": "Trayectorias sintéticas, sensibilidad 30%, eje vertical de 1080 px. Excluye webcam, inferencia y Qt.",
               "resultados": {}}
    for fps in (10, 15, 30):
        informe["resultados"][str(fps)] = {
            tipo: {"antes": medir(antes.PunteroRelativo, fps, tipo),
                   "despues": medir(PunteroRelativo, fps, tipo)}
            for tipo in ("subida", "subida_pequena", "temblor")}
    informe["cadencia"] = medir_cadencia()
    args.guardar.parent.mkdir(parents=True, exist_ok=True)
    args.guardar.write_text(json.dumps(informe, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(informe["resultados"]["15"], ensure_ascii=False))
    print(json.dumps(informe["cadencia"], ensure_ascii=False))


if __name__ == "__main__":
    main()
