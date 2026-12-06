"""Guion de clics voluntarios y movimientos sin clic. Solo cuenta intenciones."""
import argparse
from collections import Counter
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from herramientas import probar_gestos as sonda  # noqa: E402
from gestos_engine import InterpreteDeGestos, Mano  # noqa: E402
from gestos_camara import manos_desde_resultado  # noqa: E402
from gestos_registro import RegistroDeGestos  # noqa: E402

TITULO = "KALIX - prueba del pellizco (ESC para salir)"


def pasos_pellizco(repeticiones=5):
    pasos = [
        {"id": "abierta_quieta", "titulo": "MANO ABIERTA Y QUIETA", "duracion": 8.,
         "clics_esperados": 0, "ayuda": "Pulgar e indice separados; ambas manos dentro"},
        {"id": "movimiento_sin_clic", "titulo": "MUEVE LA ACTORA SIN PELLIZCAR", "duracion": 10.,
         "clics_esperados": 0, "ayuda": "Muevela despacio; pulgar e indice siempre separados"},
    ]
    for n in range(1, repeticiones + 1):
        pasos.extend([
            {"id": f"abrir_{n}", "titulo": f"[{n}/{repeticiones}] ABRE BIEN LOS DEDOS",
             "duracion": 4., "clics_esperados": 0,
             "ayuda": "Separa pulgar e indice; deja la actora quieta"},
            {"id": f"cerrar_{n}", "titulo": f"[{n}/{repeticiones}] PELLIZCO: MANTEN",
             "duracion": 4., "clics_esperados": 1,
             "ayuda": "Solo puntas de pulgar e indice juntas; otros 3 dedos estirados"},
            {"id": f"soltar_{n}", "titulo": f"[{n}/{repeticiones}] SUELTA Y ABRE",
             "duracion": 4., "clics_esperados": 0,
             "ayuda": "Abre otra vez y espera; no hagas otro pellizco"},
        ])
    return pasos


def paso_en_tiempo(pasos, transcurrido):
    borde = 0.
    for paso in pasos:
        fin = borde + paso["duracion"]
        if borde <= transcurrido < fin:
            return paso, fin - transcurrido
        borde = fin
    return None, 0.


def pasos_teclado_raton():
    return [
        {"id": "teclado", "titulo": "ESCRIBE CON LA ACTORA", "duracion": 20.,
         "clics_esperados": 0, "requiere_pareja": False, "esperar_tecla": True,
         "ayuda": "Pulsa letras en esta ventana; manten la LLAVE abierta"},
        {"id": "raton", "titulo": "USA EL RATON CON LA ACTORA", "duracion": 20.,
         "clics_esperados": 0, "requiere_pareja": False,
         "ayuda": "Mueve y pulsa dentro de la imagen; manten la LLAVE abierta"},
    ]


class RelojDeGuion:
    """Los pasos gestuales consumen tiempo solo con permiso y apertura previa.

    Teclado/ratón consumen tiempo real aunque la actora quede fuera de cámara:
    esa ausencia forma parte de lo que se está comprobando.
    """

    def __init__(self, pasos):
        self.pasos = pasos
        self.transcurrido = 0.
        self.ultimo = None
        self.anterior_valido = False
        self.pausa_desde = None
        self.paso_actual = None
        self.cierre_visto = False
        self.espera = None

    def actualizar(self, ahora, diagnostico, intenciones=(), actividad=None):
        paso, _ = paso_en_tiempo(self.pasos, self.transcurrido)
        if paso is None:
            return None, 0., False
        if paso["id"] != self.paso_actual:
            self.paso_actual = paso["id"]
            self.cierre_visto = False
            self.anterior_valido = False
        if "gesto_clic" in intenciones:
            self.cierre_visto = True
        self.espera = None
        if paso.get("requiere_pareja", True) and not diagnostico.get("habilitado", False):
            self.espera = "pareja"
        elif paso["clics_esperados"] and not diagnostico.get("pellizco_preparado", False):
            self.espera = "apertura"
        elif paso.get("esperar_cierre") and not self.cierre_visto:
            self.espera = "cierre"
        elif paso.get("esperar_cierre") and not diagnostico.get("cerrado", False):
            self.espera = "sostener"
        elif paso.get("esperar_tecla") and not (actividad or {}).get("teclas", 0):
            self.espera = "tecla"
        valido = self.espera is None
        if self.ultimo is not None and self.anterior_valido and valido:
            # No se traslada el sobrante de un paso al siguiente.
            restante = paso_en_tiempo(self.pasos, self.transcurrido)[1]
            self.transcurrido += min(ahora - self.ultimo, restante)
        self.ultimo = ahora
        self.anterior_valido = valido
        self.pausa_desde = (None if valido else
                            self.pausa_desde if self.pausa_desde is not None else ahora)
        paso, restante = paso_en_tiempo(self.pasos, self.transcurrido)
        return paso, restante, not valido


def pasos_inputs_con_pareja():
    return [dict(p, requiere_pareja=True) for p in pasos_teclado_raton()]


def resumir_pasos(pasos, fotogramas):
    resultados = []
    for paso in pasos:
        fs = [f for f in fotogramas if f["contexto"].get("paso") == paso["id"]]
        intenciones = Counter(i for f in fs for i in f["intenciones"])
        habilitados = sum(f["diagnostico"]["habilitado"] for f in fs)
        con_permiso = Counter()
        anterior_actividad = {}
        for f in fs:
            actual = f["contexto"].get("actividad", {})
            if f["diagnostico"]["habilitado"]:
                for tipo, cantidad in actual.items():
                    con_permiso[tipo] += max(0, cantidad-anterior_actividad.get(tipo, 0))
            anterior_actividad = actual
        valores = []
        for f in fs:
            idx = f["diagnostico"].get("actor")
            if idx is not None and f["diagnostico"]["habilitado"]:
                # El mismo cálculo y geometría que usa KALIX, sin duplicar fórmula.
                m = f["manos"][idx]
                valor = Mano(m["puntos"], tamano=m["tamano"]).pellizco
                if valor is not None:
                    valores.append(valor)
        resultados.append({
            **paso, "fotogramas": len(fs), "habilitados": habilitados,
            "cobertura": habilitados / len(fs) if fs else 0.,
            "dos_manos": sum(len(f.get("manos", [])) == 2 for f in fs),
            "actividad_con_permiso": dict(con_permiso),
            "intenciones": dict(intenciones), "clics": intenciones["gesto_clic"],
            "pellizco_minimo": min(valores) if valores else None,
            "pellizco_maximo": max(valores) if valores else None,
            "pellizco_mediana": statistics.median(valores) if valores else None,
        })
    return resultados


def ejecutar(camara=0, guardar=None, repeticiones=5, fps=15, arranque=8.,
             espera_encuadre=300., pasos=None, teclado_raton=False, espera_pareja=90.,
             umbral_cierre=None, confirmar_cierre=False):
    pasos = pasos if pasos is not None else pasos_pellizco(repeticiones)
    if teclado_raton:
        pasos = pasos + pasos_teclado_raton()
    if confirmar_cierre:
        pasos = [dict(p) for p in pasos]
        for p in pasos:
            if p["id"].startswith("cerrar_"):
                p.update(esperar_cierre=True, duracion=3.)
            elif p["id"].startswith(("abrir_", "soltar_")):
                p["duracion"] = 6.
    reloj = RelojDeGuion(pasos)
    parametros = {} if umbral_cierre is None else {"umbral_cierre": umbral_cierre}
    interprete = InterpreteDeGestos(exigir_candado=True, **parametros)
    detector, procesar, _ = sonda.crear_detector(usar_gestos=True, num_manos=2)
    try:
        cap = sonda.abrir_camara(camara)
    except Exception:
        detector.close()
        raise
    cv2 = sonda.cv2
    origen = time.perf_counter()
    registro = RegistroDeGestos(interprete, origen, "pellizco_guiado")
    inicio = None
    pareja_desde = None
    ultima_inferencia = None
    manos = []
    ultimo_paso = None
    ultima_espera = None
    paso, restante, pausa = None, 0., False
    actividad = {p["id"]: {"teclas": 0, "movimientos_raton": 0, "pulsaciones_raton": 0}
                 for p in pasos}

    def registrar_raton(evento, x, y, flags, param):
        if paso is not None and paso["id"] == "raton":
            if evento == cv2.EVENT_MOUSEMOVE:
                actividad["raton"]["movimientos_raton"] += 1
            elif evento in (cv2.EVENT_LBUTTONDOWN, cv2.EVENT_RBUTTONDOWN):
                actividad["raton"]["pulsaciones_raton"] += 1

    motivo_fin = "tiempo_completado"
    print("Prueba del pellizco: no ejecuto clics ni atajos.", flush=True)
    print("Una palma fija como LLAVE; la otra semiabierta para asignar ACTORA.", flush=True)
    print("Despues abre la ACTORA y sigue el texto. ESC termina y guarda lo capturado.", flush=True)
    try:
        cv2.namedWindow(TITULO, cv2.WINDOW_AUTOSIZE)
        if any(p["id"] == "raton" for p in pasos):
            cv2.setMouseCallback(TITULO, registrar_raton)
        try:
            cv2.setWindowProperty(TITULO, cv2.WND_PROP_TOPMOST, 1)
        except cv2.error:
            pass
        while True:
            ok, marco = cap.read()
            if not ok:
                motivo_fin = "camara_sin_imagen"
                break
            marco = cv2.flip(marco, 1)
            ahora = time.perf_counter()
            if inicio is None and ahora - origen >= espera_encuadre:
                motivo_fin = "sin_pareja_en_plazo"
                break
            if ultima_inferencia is None or ahora - ultima_inferencia >= 1. / max(fps, 1):
                ultima_inferencia = ahora
                res = procesar(sonda._a_imagen_mp(marco), int((ahora - origen) * 1000))
                manos = manos_desde_resultado(res, (marco.shape[1], marco.shape[0]))
                salida = interprete.observar(manos, ahora)
                if inicio is not None:
                    # El fotograma pertenece al aviso que el usuario veía.
                    # El cambio de paso se publica después de registrarlo.
                    paso, restante = paso_en_tiempo(pasos, reloj.transcurrido)
                contexto = ({"fase": "medida", "paso": paso["id"],
                             "clics_esperados": paso["clics_esperados"],
                             "pausa": pausa, "actividad": dict(actividad[paso["id"]])}
                            if paso else {"fase": "encuadre"})
                registro.anotar(manos, ahora, salida, interprete.diagnostico, contexto)
                for intencion in salida:
                    print(f"  {ahora - origen:.3f}s  {contexto.get('paso', 'encuadre')}  {intencion}",
                          flush=True)
                if inicio is None:
                    if interprete.diagnostico["habilitado"]:
                        pareja_desde = pareja_desde if pareja_desde is not None else ahora
                        if ahora - pareja_desde >= arranque:
                            # El último fotograma de encuadre se conserva como tal.
                            # La primera fase arranca después, sin reiniciar el motor.
                            inicio = ahora
                    else:
                        pareja_desde = None
                if inicio is not None:
                    actividad_paso = actividad[paso["id"]] if paso else None
                    paso, restante, pausa = reloj.actualizar(ahora, interprete.diagnostico,
                                                            salida, actividad_paso)
                    if paso is None:
                        break
                    if reloj.pausa_desde is not None and ahora - reloj.pausa_desde >= espera_pareja:
                        motivo_fin = "espera_agotada_" + (reloj.espera or "pareja")
                        break
            diagnostico = interprete.diagnostico
            sonda._dibujar_pareja(marco, manos, diagnostico)
            if paso is None:
                resto = max(0., arranque - (ahora - pareja_desde)) if pareja_desde is not None else arranque
                titulo = "COLOCATE" if diagnostico.get("habilitado") else "NECESITO LLAVE Y ACTORA"
                ayuda = "LLAVE abierta; ACTORA semiabierta para asignar, luego abrela"
                pie = f"empieza en {resto:.1f}s" if pareja_desde is not None else "Muestra ambas manos dentro del cuadro"
                color = (0, 200, 255)
            else:
                if ultimo_paso != paso["id"]:
                    print(f"\n{paso['titulo']} ({paso['duracion']:.1f}s): {paso['ayuda']}", flush=True)
                    ultimo_paso = paso["id"]
                titulo, ayuda = paso["titulo"], paso["ayuda"]
                idx = diagnostico.get("actor")
                valor = manos[idx].pellizco if idx is not None else None
                pel = f"{valor:.2f}" if valor is not None else "--"
                pie = f"{restante:.1f}s   separacion: {pel}"
                color = (0, 255, 0) if paso["clics_esperados"] else (0, 200, 255)
                if pausa:
                    if reloj.espera == "cierre":
                        pie = "Esperando UN pellizco; despues sostener 3 segundos"
                        color = (0, 200, 255)
                    elif reloj.espera == "tecla":
                        ayuda = "Haz clic DENTRO de esta imagen y pulsa letras con la ACTORA"
                        pie = "Esperando primera tecla: aun no empiezan los 20 segundos"
                        color = (0, 200, 255)
                    else:
                        titulo = "PAUSA: RECUPERA LA PAREJA"
                        ayuda = ("LLAVE abierta; ACTORA semiabierta para asignar, luego abrela"
                                 if reloj.espera == "pareja" else
                                 "ABRE pulgar e indice con los otros 3 dedos estirados"
                                 if reloj.espera == "apertura" else
                                 "El cierre se solto antes de tiempo; manten el pellizco")
                        pie = f"Reloj detenido: quedan {restante:.1f}s del paso"
                        color = (0, 80, 255)
                if reloj.espera != ultima_espera:
                    if reloj.espera:
                        print(f"  Espera: {reloj.espera}. {ayuda}", flush=True)
                    ultima_espera = reloj.espera
                if paso["id"] == "teclado" and not pausa:
                    pie += f"   teclas: {actividad['teclado']['teclas']}"
            ayudas = [ayuda, "La LLAVE queda fija; solo trabaja la ACTORA",
                      "No se ejecuta ningun clic real"]
            if paso is not None and paso["clics_esperados"] and reloj.espera in (None, "cierre"):
                ayudas.insert(1, "NO SEPARES las puntas hasta SUELTA Y ABRE")
            sonda._cartel(marco, titulo, ayudas, pie, color)
            cv2.imshow(TITULO, marco)
            tecla = cv2.waitKey(1) & 0xFF
            if tecla == 27:
                motivo_fin = "esc"
                break
            if paso is not None and paso["id"] == "teclado" and tecla != 255:
                actividad["teclado"]["teclas"] += 1
    except KeyboardInterrupt:
        motivo_fin = "interrumpido"
    except Exception:
        motivo_fin = "error"
        raise
    finally:
        error_original = sys.exc_info()[0] is not None
        errores_limpieza = []
        for nombre, liberar in (("camara", cap.release), ("ventanas", cv2.destroyAllWindows),
                                ("detector", detector.close)):
            try:
                liberar()
            except Exception as error:
                errores_limpieza.append({"recurso": nombre, "error": str(error)})
        if errores_limpieza and motivo_fin != "error":
            motivo_fin = "error_limpieza"
        resultados = resumir_pasos(pasos, registro.datos["fotogramas"])
        if guardar:
            registro.guardar(guardar, pasos=resultados, motivo_fin=motivo_fin,
                             actividad=actividad, reloj="pausa_segun_requiere_pareja",
                             errores_limpieza=errores_limpieza)
        if errores_limpieza:
            print(f"Errores al cerrar la sonda: {errores_limpieza}", flush=True)
            if not error_original:
                raise RuntimeError("Fallo al cerrar la sonda; informe conservado")
    print("\nPaso                           clics/esperados   permiso activo", flush=True)
    for r in resultados:
        print(f"{r['id']:<30} {r['clics']:>2}/{r['clics_esperados']:<2}              {r['cobertura']:.0%}")
    print(f"Fin: {motivo_fin}. Toma: {guardar or 'sin archivo'}", flush=True)
    return registro.datos


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--camara", type=int, default=0)
    parser.add_argument("--guardar", required=True, help="JSON completo de la toma")
    parser.add_argument("--repeticiones", type=int, default=5)
    parser.add_argument("--arranque", type=float, default=8.)
    parser.add_argument("--teclado-raton", action="store_true",
                        help="Añadir 20 s de teclado y 20 s de ratón; cuenta actividad sin guardar teclas")
    parser.add_argument("--solo-cierre-raton", action="store_true",
                        help="Un cierre sostenido y 20 s de ratón físico")
    parser.add_argument("--solo-inputs", action="store_true",
                        help="Solo teclado y ratón físicos; evita repetir pellizcos ya medidos")
    parser.add_argument("--inputs-con-pareja", action="store_true",
                        help="Con --solo-inputs, pausa al perder permiso; mide ambas manos visibles")
    parser.add_argument("--umbral-cierre", type=float,
                        help="Probar un umbral alternativo sin modificar KALIX")
    parser.add_argument("--confirmar-cierre", action="store_true",
                        help="Esperar la detección del pellizco y medir tres segundos sostenido")
    args = parser.parse_args()
    if args.repeticiones < 1 or args.arranque < 0:
        parser.error("Repeticiones debe ser positivo y arranque no negativo.")
    if args.umbral_cierre is not None and not 0 < args.umbral_cierre < .83:
        parser.error("El umbral de cierre debe estar entre 0 y 0,83.")
    if args.solo_cierre_raton and args.teclado_raton:
        parser.error("Elige solo uno de los dos guiones de actividad.")
    if args.solo_inputs and (args.solo_cierre_raton or args.teclado_raton):
        parser.error("--solo-inputs ya incluye teclado y ratón; no combinar guiones")
    if args.inputs_con_pareja and not args.solo_inputs:
        parser.error("--inputs-con-pareja requiere --solo-inputs")
    pasos = ((pasos_inputs_con_pareja() if args.inputs_con_pareja else pasos_teclado_raton())
             if args.solo_inputs else
             pasos_pellizco(1)[2:] + pasos_teclado_raton()[1:] if args.solo_cierre_raton else None)
    ejecutar(args.camara, args.guardar, args.repeticiones, arranque=args.arranque,
             teclado_raton=args.teclado_raton, pasos=pasos,
             umbral_cierre=args.umbral_cierre, confirmar_cierre=args.confirmar_cierre)


if __name__ == "__main__":
    main()
