"""Tomas reproducibles de landmarks e intenciones. No importa cámara ni MediaPipe."""
import json
import math
from pathlib import Path

from gestos_engine import InterpreteDeGestos, Mano

VERSION = 2


class RegistroDeGestos:
    def __init__(self, interprete, origen=0.0, modo="silencio"):
        self.origen = origen
        self.datos = {"version": VERSION, "modo": modo,
                      "configuracion": interprete.configuracion(), "fotogramas": []}

    def anotar(self, manos, ahora, intenciones, diagnostico, contexto=None):
        self.datos["fotogramas"].append({
            "t": ahora - self.origen,
            "manos": [{"puntos": list(m.puntos), "gesto": m.gesto,
                       "confianza": m.confianza, "lado": m.lado,
                       "tamano": m.tamano} for m in manos],
            "diagnostico": dict(diagnostico),
            "intenciones": list(intenciones),
            "contexto": dict(contexto or {}),
        })

    def guardar(self, ruta, **resumen):
        # Los contadores antiguos se conservan en el resumen, sin pisar la
        # secuencia completa llamada fotogramas.
        datos = dict(self.datos, resumen=resumen)
        Path(ruta).write_text(json.dumps(datos, ensure_ascii=False, indent=1,
                                        allow_nan=False), encoding="utf-8")


def cargar_toma(ruta):
    datos = json.loads(Path(ruta).read_text(encoding="utf-8"))
    if not isinstance(datos, dict) or datos.get("version") != VERSION:
        raise ValueError("Esta toma no tiene la secuencia completa de versión 2; "
                         "los retratos antiguos no se pueden reproducir.")
    if not isinstance(datos.get("fotogramas"), list):
        raise ValueError("Falta la lista de fotogramas.")
    return datos


def _numero(valor):
    return isinstance(valor, (int, float)) and not isinstance(valor, bool) and math.isfinite(valor)


def _mano(datos):
    puntos = datos.get("puntos")
    if (not isinstance(puntos, list) or len(puntos) != 21
            or any(not isinstance(p, (list, tuple)) or len(p) != 2
                   or not all(_numero(v) for v in p) for p in puntos)):
        raise ValueError("Una mano debe contener 21 pares de coordenadas finitas.")
    confianza = datos.get("confianza", 0.0)
    if not _numero(confianza) or not 0 <= confianza <= 1:
        raise ValueError("Confianza de mano inválida.")
    tamano = datos.get("tamano")
    if tamano is not None and (not isinstance(tamano, (list, tuple)) or len(tamano) != 2
                              or not all(_numero(v) and v > 0 for v in tamano)):
        raise ValueError("Tamaño de fotograma inválido.")
    return Mano(puntos, datos.get("gesto", "None"), confianza,
                datos.get("lado"), tamano=tamano)


def reproducir_toma(datos, configuracion=None, diagnosticar=False):
    """Repite TODOS los fotogramas, incluso los vacíos, con sus tiempos originales.

    Devuelve eventos y diferencias respecto de lo grabado; no ejecuta las
    intenciones. Una configuración alternativa sirve para comparar arreglos.
    """
    if datos.get("version") != VERSION or not isinstance(datos.get("fotogramas"), list):
        raise ValueError("Se necesita una toma completa de versión 2.")
    config = dict(datos.get("configuracion", {}))
    # Las tomas v2 anteriores a la puerta de postura medían solo distancia.
    # Su reproducción conserva esa regla salvo comparación explícita.
    config.setdefault("exigir_pose_pellizco", False)
    config.setdefault("confirmacion_apertura", 1)
    # Las tomas anteriores olvidaban identidad al perder confianza de llave.
    config.setdefault("identidad_pareja_estricta", False)
    # Antes del ajuste medido del 11/10, señalar no admitía un recorrido corto.
    config.setdefault("desplazamiento_indice_minimo", None)
    config.setdefault("tolerancia_indice", 0.)
    config.update(configuracion or {})
    interprete = InterpreteDeGestos(**config)
    eventos, diferencias, estados = [], [], []
    anterior_t = -1.0
    anterior_estado = None
    pasos = {}
    for n, fotograma in enumerate(datos["fotogramas"]):
        t = fotograma.get("t")
        if not _numero(t) or t < 0 or t <= anterior_t:
            raise ValueError(f"Tiempo inválido o no creciente en fotograma {n}.")
        anterior_t = t
        manos = [_mano(m) for m in fotograma.get("manos", [])]
        salida = interprete.observar(manos, t)
        diagnostico = interprete.diagnostico
        if diagnosticar:
            contexto = fotograma.get("contexto", {})
            fase, paso = contexto.get("fase", "sin_fase"), contexto.get("paso")
            clave = (fase, paso)
            resumen = pasos.setdefault(clave, {
                "fase": fase, "paso": paso, "fotogramas": 0, "con_dos_manos": 0,
                "con_permiso": 0, "estados_deslizamiento": {},
                "avance_derecha_maximo": 0., "avance_izquierda_maximo": 0.,
                "intenciones": [],
            })
            resumen["fotogramas"] += 1
            resumen["con_dos_manos"] += len(manos) == 2
            resumen["con_permiso"] += bool(diagnostico["habilitado"])
            motivo = diagnostico["deslizamiento_estado"]
            motivos = resumen["estados_deslizamiento"]
            motivos[motivo] = motivos.get(motivo, 0) + 1
            avance = diagnostico["deslizamiento_avance"]
            if avance is not None:
                resumen["avance_derecha_maximo"] = max(resumen["avance_derecha_maximo"], avance)
                resumen["avance_izquierda_maximo"] = max(resumen["avance_izquierda_maximo"], -avance)
            resumen["intenciones"].extend({"t": t, "id": i} for i in salida)
        eventos.extend({"t": t, "fotograma": n, "intencion": i,
                        "diagnostico": diagnostico} for i in salida)
        if salida != fotograma.get("intenciones", []):
            diferencias.append({"t": t, "fotograma": n,
                                "grabado": fotograma.get("intenciones", []),
                                "reproducido": salida})
        estado = diagnostico["estado"]
        if estado != anterior_estado:
            estados.append({"t": t, "estado": estado})
            anterior_estado = estado
    informe = {"fotogramas": len(datos["fotogramas"]), "eventos": eventos,
            "diferencias": diferencias, "transiciones": estados,
            "configuracion": interprete.configuracion()}
    if diagnosticar:
        informe["diagnostico_pasos"] = list(pasos.values())
    return informe
