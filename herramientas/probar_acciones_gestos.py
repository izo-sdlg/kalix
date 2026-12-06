"""Acciones reales en ventana vacía, iniciadas solo por gestos del usuario.

Usa cámara, intérprete, señal Qt, despachador y manejadores del producto.
No inicia voz, IA, macros ni red. Rechaza acciones con otra ventana activa
o clics cuyo puntero no esté sobre el botón de prueba. Opcionalmente comprueba
victoria para mover exclusivamente esta ventana entre dos monitores.
"""
import argparse
import ctypes
import json
import os
from pathlib import Path
import sys
import time
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


class PreparacionDeAccion:
    """Espera una postura estable en fotogramas nuevos, sin pedir bajar las manos."""

    def __init__(self, intencion, estabilidad=1.2, ambos_lados=False):
        self.intencion = intencion
        self.estabilidad = estabilidad
        self.ambos_lados = ambos_lados
        self.desde = None
        self.ultimo_t = None
        self.progreso = 0.

    def actualizar(self, diagnostico, puntero_en_boton=True):
        t = diagnostico.get("t")
        if t is None or t == self.ultimo_t:
            return False
        anterior_t, self.ultimo_t = self.ultimo_t, t
        valido = diagnostico.get("habilitado") and diagnostico.get("deslizamiento_reposo", 0.) == 0.
        if self.intencion == "gesto_clic":
            valido = valido and puntero_en_boton
            valido = valido and diagnostico.get("pellizco_preparado") and not diagnostico.get("cerrado")
            valido = valido and diagnostico.get("pose_pellizco_valida")
        else:
            x = diagnostico.get("actor_x")
            if self.intencion in ("gesto_pestana_siguiente", "gesto_pestana_anterior"):
                objetivo = .5 if self.ambos_lados else (
                    .35 if self.intencion == "gesto_pestana_siguiente" else .75)
                valido = valido and x is not None and abs(x - objetivo) <= .08
            valido = valido and diagnostico.get("actor_gesto") == "Pointing_Up"
            valido = valido and diagnostico.get("actor_confianza", 0.) >= .60
        # Un hueco de captura no cuenta como sostener la postura.
        if not valido or (anterior_t is not None and t - anterior_t > .3):
            self.desde = None
            self.progreso = 0.
            return False
        if self.desde is None:
            self.desde = t
        self.progreso = min(1., (t - self.desde) / self.estabilidad)
        return self.progreso >= 1.


def recoger_aprobadas(informe):
    """Continuar solo los efectos observados; un booleano sin evidencia no basta."""
    if (not isinstance(informe, dict) or informe.get("salida_real") is not True
            or informe.get("ventana_destino") != "fixture propia"):
        raise ValueError("La continuación necesita un informe de acciones en la ventana de prueba.")
    evidencias = informe.get("eventos", []) + informe.get("evidencias_previas", [])
    resultados = informe.get("resultados", {})
    conocidas = {"gesto_pestana_siguiente", "gesto_pestana_anterior", "gesto_clic", "gesto_colocar_ventana"}
    pruebas = [e for e in evidencias if e.get("evento") == "efecto_real"
               and e.get("correcto") is True and e.get("id") in conocidas
               and resultados.get(e["id"]) is True]
    return {e["id"]: True for e in pruebas}, pruebas


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--guardar", type=Path, required=True)
    parser.add_argument("--comprobar-ui", action="store_true",
                        help="Construir y cerrar sin cámara ni entradas")
    parser.add_argument("--continuar", type=Path,
                        help="Retomar un informe anterior sin repetir los efectos ya comprobados")
    ventanas = parser.add_mutually_exclusive_group()
    ventanas.add_argument("--incluir-ventana", action="store_true",
                          help="Añadir victoria para mover solo esta ventana entre dos monitores")
    ventanas.add_argument("--solo-ventana", action="store_true",
                          help="Comprobar solo victoria entre monitores, sin repetir pestañas/clic")
    args = parser.parse_args()
    aprobadas, evidencias = {}, []
    if args.continuar:
        try:
            aprobadas, evidencias = recoger_aprobadas(json.loads(args.continuar.read_text(encoding="utf-8")))
        except (OSError, ValueError, TypeError, KeyError, AttributeError) as error:
            parser.error(str(error))
    ruta_landmarks = args.guardar.with_name(args.guardar.stem + "_landmarks.json")
    if args.guardar.exists():
        parser.error("El informe ya existe")
    if ruta_landmarks.exists():
        parser.error("El registro de trayectorias ya existe")
    from PyQt6.QtCore import QThread, QTimer
    from PyQt6.QtWidgets import QApplication, QWidget, QVBoxLayout, QLabel, QPushButton, QTabWidget
    from PyQt6.QtGui import QCursor, QImage, QPixmap, QKeySequence, QShortcut
    from kalix_neural import NeuralThread
    from kalix_intenciones import Intencion, Registro
    from vision_engine import CamaraCompartida
    from gestos_registro import RegistroDeGestos, reproducir_toma
    import gestos_camara

    app = QApplication([sys.argv[0]])
    app.setQuitOnLastWindowClosed(True)
    if ((args.incluir_ventana or args.solo_ventana) and not args.comprobar_ui
            and len({s.geometry().getRect() for s in app.screens()}) < 2):
        parser.error("Mover la ventana necesita dos monitores con escritorio extendido.")
    ventana = QWidget()
    ventana.setWindowTitle("KALIX — prueba controlada de acciones")
    ventana.resize(980, 780)
    layout = QVBoxLayout(ventana)
    titulo = QLabel("Prueba final: siguiente, anterior y clic")
    titulo.setStyleSheet("font-size: 25px; font-weight: bold")
    layout.addWidget(titulo)
    ayuda = QLabel("Espera. La cámara se abrirá al pulsar INICIAR. Solo esta ventana recibe acciones.")
    ayuda.setWordWrap(True)
    ayuda.setStyleSheet("font-size: 19px")
    layout.addWidget(ayuda)
    preview = QLabel("VISTA DE CÁMARA · se abrirá al pulsar INICIAR")
    preview.setMinimumHeight(300)
    layout.addWidget(preview)
    tabs = QTabWidget()
    tabs.setMaximumHeight(110)
    tabs.addTab(QWidget(), "Pestaña A")
    tabs.addTab(QWidget(), "Pestaña B")
    tabs.addTab(QWidget(), "Pestaña C")
    tabs.setCurrentIndex(1)
    layout.addWidget(tabs)
    boton = QPushButton("BOTÓN DE PRUEBA · 0 clics")
    boton.setMinimumHeight(85)
    layout.addWidget(boton)
    iniciar = QPushButton("INICIAR comprobación")
    layout.addWidget(iniciar)
    estado = QLabel("Gestos apagados")
    layout.addWidget(estado)
    diagnostico_visible = QLabel("Permiso cerrado · espera a iniciar")
    diagnostico_visible.setWordWrap(True)
    diagnostico_visible.setStyleSheet("font-size: 18px")
    layout.addWidget(diagnostico_visible)
    datos = {"sin_voz_ni_ia": True, "salida_real": True,
             "ventana_destino": "fixture propia", "resultados": dict(aprobadas), "eventos": [],
             "evidencias_previas": evidencias}
    if args.continuar:
        datos["continuacion_de"] = str(args.continuar.resolve())
    inicio = time.monotonic()
    fase = "esperando"
    desde = inicio
    clics = 0
    base_clics = 0
    pendiente = False
    pendiente_destino = None
    pantalla_inicial = None
    cerrado = False
    inicio_medida = None
    indice = 0
    preparacion = None
    pasos = [("gesto_pestana_siguiente", "DESLIZA ACTORA A LA DERECHA", 1),
             ("gesto_pestana_anterior", "DESLIZA ACTORA A LA IZQUIERDA", 0),
             ("gesto_clic", "HAZ UN PELLIZCO", None)]
    if args.solo_ventana:
        pasos = []
    if args.incluir_ventana or args.solo_ventana:
        pasos.append(("gesto_colocar_ventana", "HAZ VICTORIA CON ACTORA", None))
        titulo.setText("Prueba: ventana al otro monitor" if args.solo_ventana
                       else "Prueba: pestañas, clic y ventana al otro monitor")
    pasos = [p for p in pasos if p[0] not in aprobadas]
    if not pasos:
        parser.error("Todos los pasos de esta variante ya tienen efecto aprobado.")
    primera_direccion_libre = {"gesto_pestana_siguiente", "gesto_pestana_anterior"}.issubset({p[0] for p in pasos})
    if args.continuar:
        etiquetas = {"gesto_pestana_siguiente": "pestaña siguiente", "gesto_pestana_anterior": "pestaña anterior",
                     "gesto_clic": "clic", "gesto_colocar_ventana": "ventana al otro monitor"}
        titulo.setText("Pendiente: " + " · ".join(etiquetas[p[0]] for p in pasos))
    registro_trayectorias = None
    crear_bucle_real = gestos_camara.BucleDeGestos

    def crear_bucle_registrado(*a, **k):
        nonlocal registro_trayectorias
        bucle = crear_bucle_real(*a, **k)
        registro_trayectorias = RegistroDeGestos(
            bucle.interprete, origen=time.perf_counter(), modo="acciones_controladas")
        observar_real = bucle.interprete.observar
        def observar(manos, ahora):
            salida = observar_real(manos, ahora)
            registro_trayectorias.anotar(manos, ahora, salida,
                                        bucle.interprete.diagnostico,
                                        contexto={"fase": fase, "paso": indice})
            return salida
        bucle.interprete.observar = observar
        return bucle
    # Solo dentro de este proceso de sonda; el intérprete sigue siendo el real.
    gestos_camara.BucleDeGestos = crear_bucle_registrado

    # QThread inicializa sus señales; no ejecutar el constructor con motores.
    neural = NeuralThread.__new__(NeuralThread)
    QThread.__init__(neural)
    neural.gestos_activos = False
    neural._sesion_gestos = 0
    neural.bucle_gestos = None
    neural.vision = SimpleNamespace(camara=CamaraCompartida())
    neural.registro = Registro([
        Intencion(nombre, n, getattr(neural, "_h_" + nombre), solo_gesto=True)
        for n, (nombre, _, _) in enumerate(pasos)])

    def anotar(evento, **campos):
        registro = {"t": time.monotonic()-inicio, "fase": fase, "evento": evento, **campos}
        datos["eventos"].append(registro)
        print(json.dumps(registro, ensure_ascii=False), flush=True)

    neural.terminal_signal.connect(lambda texto: anotar("terminal", texto=texto))
    neural.estado_gestos_signal.connect(estado.setText)
    neural._responder = lambda *a, **k: anotar("error_handler", detalle=str(a))
    usuario = ctypes.windll.user32
    usuario.GetForegroundWindow.restype = ctypes.c_void_p

    def propio_foco():
        pid = ctypes.c_ulong()
        usuario.GetWindowThreadProcessId(ctypes.c_void_p(usuario.GetForegroundWindow()), ctypes.byref(pid))
        return pid.value == os.getpid() and ventana.isActiveWindow()

    def recibir(nombre, sesion):
        nonlocal pendiente, pendiente_destino, pantalla_inicial
        if cerrado:
            return
        anotar("intencion", id=nombre, permiso=bool(neural.bucle_gestos and
                neural.bucle_gestos.interprete.diagnostico.get("habilitado")))
        if (fase == "accion" and indice == 0 and primera_direccion_libre
                and not pendiente and nombre == pasos[1][0]):
            # La primera dirección es libre; la segunda verifica la contraria.
            pasos[0], pasos[1] = pasos[1], pasos[0]
        if fase != "accion" or nombre != pasos[indice][0] or pendiente:
            anotar("omitida", motivo="fuera del paso esperado")
            return
        if not propio_foco():
            anotar("omitida", motivo="otra ventana activa")
            return
        if nombre == "gesto_clic" and not boton.rect().contains(boton.mapFromGlobal(QCursor.pos())):
            anotar("omitida", motivo="puntero fuera del botón")
            return
        pendiente = True
        pantalla_inicial = ventana.screen().geometry().getRect()
        pendiente_destino = (tabs.currentIndex() + (
            1 if nombre == "gesto_pestana_siguiente" else -1)) % tabs.count()
        neural._ejecutar_gesto(nombre, sesion)
        QTimer.singleShot(750 if nombre == "gesto_colocar_ventana" else 300, verificar)

    neural.gesto_signal.connect(recibir)

    def cambiar(nueva, mensaje):
        nonlocal fase, desde
        fase, desde = nueva, time.monotonic()
        ayuda.setText(mensaje)
        anotar("fase")

    def preparar():
        nonlocal preparacion
        preparacion = PreparacionDeAccion(pasos[indice][0], ambos_lados=indice == 0 and primera_direccion_libre)
        titulo.setText("PREPARA LAS MANOS · el aviso empezará automáticamente")
        texto = ("Cierra LLAVE y recoloca ACTORA sin permiso. "
                 "Mantén ambas manos levantadas; no cambies la cámara al escritorio.")
        if pasos[indice][0] == "gesto_clic":
            texto += " Sitúa el puntero sobre BOTÓN DE PRUEBA y vuelve a levantar las manos."
            texto += " Separa pulgar e índice y mantén los otros tres dedos estirados."
        elif pasos[indice][0] == "gesto_colocar_ventana":
            texto += " ACTORA señala arriba para preparar; el aviso pedirá victoria. Esta ventana irá al otro monitor."
        elif indice == 0 and primera_direccion_libre:
            texto += " Lleva ACTORA a la marca central INICIO; señala arriba con su índice."
        elif pasos[indice][0] == "gesto_pestana_siguiente":
            texto += " Lleva ACTORA a la marca INICIO de la izquierda; señala arriba con su índice."
        else:
            texto += " Lleva ACTORA a la marca INICIO de la derecha; señala arriba con su índice."
        texto += " Abre la palma LLAVE y sostén ambas manos hasta el aviso. No pulses otro botón."
        cambiar("preparar", texto)
        iniciar.setText("CANCELAR prueba")
        iniciar.setEnabled(True)

    def verificar():
        nonlocal indice, pendiente
        nombre, _, destino = pasos[indice]
        if nombre == "gesto_clic":
            bien = clics > base_clics
        elif nombre == "gesto_colocar_ventana":
            bien = ventana.screen().geometry().getRect() != pantalla_inicial
        else:
            bien = tabs.currentIndex() == pendiente_destino
        datos["resultados"][nombre] = bool(bien)
        anotar("efecto_real", id=nombre, correcto=bool(bien), pestaña=tabs.currentIndex(), clics=clics,
               pantalla_antes=pantalla_inicial, pantalla_despues=ventana.screen().geometry().getRect())
        pendiente = False
        if not bien:
            terminar("efecto_no_observado")
            return
        indice += 1
        if indice == len(pasos):
            terminar("guion_completado")
        else:
            preparar()

    def pulsado():
        nonlocal clics
        clics += 1
        boton.setText(f"BOTÓN DE PRUEBA · {clics} clics")
        anotar("clic_nativo")

    boton.clicked.connect(pulsado)

    def comenzar():
        nonlocal base_clics, inicio_medida
        if cerrado:
            app.quit()
            return
        iniciar.setEnabled(False)
        try:
            if fase == "esperando":
                neural._arrancar_gestos()
                inicio_medida = time.monotonic()
                preparar()
            else:
                terminar("cerrado_por_usuario")
        except Exception as error:
            anotar("error_camara", detalle=str(error))
            terminar("error_camara")

    iniciar.clicked.connect(comenzar)

    def terminar(motivo):
        nonlocal cerrado
        if cerrado:
            return
        cerrado = True
        reloj.stop()
        neural._parar_gestos()
        datos["motivo_fin"] = motivo
        datos["camara_activa_al_final"] = neural.vision.camara.activa
        datos["gestos_activos_al_final"] = neural.gestos_activos
        if registro_trayectorias is not None:
            registro_trayectorias.guardar(ruta_landmarks, motivo_fin=motivo)
            datos["registro_landmarks"] = str(ruta_landmarks.resolve())
            informe = reproducir_toma(registro_trayectorias.datos, diagnosticar=True)
            datos["diagnostico_pasos"] = informe["diagnostico_pasos"]
            datos["diferencias_reproduccion"] = informe["diferencias"]
        datos["limites"] = ["solo esta ventana", "sin acciones sobre otras aplicaciones",
                            "fuera de fase se registra pero no ejecuta"]
        if not args.incluir_ventana and not args.solo_ventana:
            datos["limites"].append("sin Win ni colocación en otro monitor")
        args.guardar.parent.mkdir(parents=True, exist_ok=True)
        with args.guardar.open("x", encoding="utf-8") as archivo:
            json.dump(datos, archivo, ensure_ascii=False, indent=2)
        if motivo in ("cerrado_por_usuario",
                      "comprobacion_ui_sin_dispositivos", "fin_aplicacion"):
            ventana.hide()
            app.quit()
        else:
            # Conservar el error a la vista y liberar dispositivos de inmediato.
            titulo.setText("Prueba completada · efectos comprobados" if motivo == "guion_completado"
                           else "Prueba detenida · informe guardado")
            ayuda.setText({
                "guion_completado": "Se comprobaron los efectos de todos los pasos mediante tus gestos.",
                "error_camara": "No pude abrir la cámara. El registro contiene el error de acceso.",
                "fallo_detector": "El detector se detuvo. El registro conserva la trayectoria anterior al fallo.",
                "gesto_no_recibido": "No se completó la acción esperada. El informe conserva las intenciones y sus posibles bloqueos.",
                "efecto_no_observado": "El gesto llegó, pero no se observó su efecto en esta ventana.",
                "tiempo_agotado": "Terminó el tiempo disponible para esta comprobación.",
            }.get(motivo, motivo))
            preview.clear()
            estado.setText("Cámara y gestos apagados")
            diagnostico_visible.setText("Puedes cerrar esta ventana; el informe ya está guardado.")
            iniciar.setText("CERRAR")
            iniciar.setEnabled(True)

    def avanzar():
        nonlocal base_clics
        if neural.bucle_gestos:
            import cv2
            diagnostico = neural.bucle_gestos.interprete.diagnostico
            foco = propio_foco()
            if fase == "accion" and not foco and not pendiente:
                anotar("pausa_por_foco")
                preparar()
            listo = False
            puntero_en_boton = boton.rect().contains(boton.mapFromGlobal(QCursor.pos()))
            if fase == "preparar":
                listo = preparacion.actualizar(dict(diagnostico, habilitado=False)
                                               if not foco else diagnostico,
                                               puntero_en_boton=puntero_en_boton)
            if fase == "preparar" and listo:
                base_clics = clics
                tabs.setFocus()
                titulo.setText("DESLIZA ACTORA A UN LADO → O ←" if indice == 0 and primera_direccion_libre
                               else pasos[indice][1])
                instruccion = {
                    "gesto_clic": "Junta pulgar e índice una vez, con los otros tres dedos estirados.",
                    "gesto_colocar_ventana": "Haz victoria una vez: esta ventana irá al otro monitor.",
                }.get(pasos[indice][0], "Da un golpe corto y rápido hacia la flecha, con toda la mano dentro del cuadro.")
                cambiar("accion", "LLAVE VERDE: palma abierta y quieta. ACTORA AZUL: "
                        + instruccion + " Cierra LLAVE al recolocar.")
            if not foco:
                diagnostico_visible.setText("PRUEBA EN PAUSA · deja esta guía en primer plano para continuar. "
                                            "Después levanta las manos; no necesitas pulsar LISTO.")
            elif fase == "preparar" and pasos[indice][0] == "gesto_clic" and not puntero_en_boton:
                diagnostico_visible.setText("ANTES DEL PELLIZCO · cierra LLAVE y sitúa el puntero sobre BOTÓN DE PRUEBA. "
                                            "Luego levanta las manos y abre LLAVE. El aviso esperará hasta que esté colocado.")
                boton.setStyleSheet("background: #743b20; color: white; font-size: 18px;")
            elif not diagnostico.get("habilitado"):
                diagnostico_visible.setText(
                    "PERMISO CERRADO · LLAVE = palma VERDE quieta; ACTORA = mano AZUL que se mueve. "
                    "Para asignar: una palma abierta y la otra con índice arriba. "
                    "Dos palmas abiertas sin papeles previos no actúan.")
            elif fase == "preparar":
                diagnostico_visible.setText(
                    f"LLAVE VERDE quieta · ACTORA AZUL en INICIO · "
                    f"preparación {preparacion.progreso * 100:.0f}% · mantén la postura hasta el aviso")
            elif diagnostico.get("deslizamiento_estado") == "reposo":
                diagnostico_visible.setText(
                    f"PERMISO ABIERTO · espera {diagnostico['deslizamiento_reposo']:.1f} s antes de deslizar")
            else:
                avance = diagnostico.get("deslizamiento_avance") or 0.
                minimo = diagnostico.get("deslizamiento_umbral", neural.bucle_gestos.interprete.desplazamiento_minimo)
                direccion = "derecha" if avance >= 0 else "izquierda"
                diagnostico_visible.setText(
                    f"PERMISO ABIERTO · recorrido hacia {direccion}: "
                    f"{abs(avance) / minimo * 100:.0f}% del necesario · "
                    "haz un movimiento continuo con la mano dentro del cuadro")
            if puntero_en_boton:
                boton.setStyleSheet("background: #075b43; color: white; font-size: 18px;")
            marco = neural.vision.camara.ultimo_fotograma(espera=0, antiguedad_maxima=1)
            if marco is not None:
                marco = cv2.flip(marco, 1)
                posiciones = diagnostico.get("posiciones_pareja")
                if fase == "preparar" and pasos[indice][0] in ("gesto_pestana_siguiente", "gesto_pestana_anterior"):
                    objetivo = .5 if indice == 0 and primera_direccion_libre else (
                        .35 if pasos[indice][0] == "gesto_pestana_siguiente" else .75)
                    x = int(objetivo * marco.shape[1])
                    cv2.line(marco, (x, 35), (x, marco.shape[0]-10), (255, 200, 0), 2)
                    cv2.putText(marco, "INICIO ACTORA", (max(0,x-75), 25),
                                cv2.FONT_HERSHEY_SIMPLEX, .65, (255,200,0), 2)
                if fase == "accion" and pasos[indice][0] in ("gesto_pestana_siguiente", "gesto_pestana_anterior"):
                    y = marco.shape[0]-40
                    if (indice == 0 and primera_direccion_libre) or pasos[indice][0] == "gesto_pestana_siguiente":
                        cv2.arrowedLine(marco, (int(.5*marco.shape[1]),y),
                                        (int(.85*marco.shape[1]),y), (255,200,0), 5, tipLength=.2)
                    if (indice == 0 and primera_direccion_libre) or pasos[indice][0] == "gesto_pestana_anterior":
                        cv2.arrowedLine(marco, (int(.5*marco.shape[1]),y),
                                        (int(.15*marco.shape[1]),y), (255,200,0), 5, tipLength=.2)
                if posiciones:
                    for nombre, punto, color in zip(("LLAVE: QUIETA", "ACTORA: MUEVE"), posiciones,
                                                   ((0,255,0), (255,200,0))):
                        x, y = int(punto[0]*marco.shape[1]), int(punto[1]*marco.shape[0])
                        cv2.circle(marco, (x,y), 18, color, 3)
                        cv2.putText(marco, nombre, (max(0,min(x-85,marco.shape[1]-220)), max(55,y-35)),
                                    cv2.FONT_HERSHEY_SIMPLEX, .65, color, 3)
                rgb = cv2.cvtColor(marco, cv2.COLOR_BGR2RGB)
                imagen = QImage(rgb.data, rgb.shape[1], rgb.shape[0], rgb.strides[0], QImage.Format.Format_RGB888).copy()
                preview.setPixmap(QPixmap.fromImage(imagen).scaledToHeight(300))
        if neural.bucle_gestos and neural.bucle_gestos.error:
            terminar("fallo_detector")
            return
        if inicio_medida is not None and time.monotonic()-inicio_medida > 300:
            terminar("tiempo_agotado")
        elif fase == "accion" and time.monotonic()-desde > 30:
            terminar("gesto_no_recibido")

    def cerrar(evento):
        if cerrado:
            evento.accept()
            app.quit()
        else:
            evento.ignore()
            terminar("cerrado_por_usuario")

    ventana.closeEvent = cerrar
    escape = QShortcut(QKeySequence("Escape"), ventana)
    escape.activated.connect(ventana.close)
    reloj = QTimer()
    reloj.timeout.connect(avanzar)
    if args.comprobar_ui:
        terminar("comprobacion_ui_sin_dispositivos")
        return 0
    reloj.start(100)
    ventana.show()
    try:
        app.exec()
    finally:
        terminar("fin_aplicacion")
    return 0 if all(datos["resultados"].get(p[0]) for p in pasos) else 1


if __name__ == "__main__":
    sys.exit(main())
