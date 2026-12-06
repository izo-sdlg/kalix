"""Guion en la ventana real de KALIX: puño, reactivación y atajo físico.

No ejecuta clics ni atajos gestuales. Con --aec-biblioteca reproduce voz real,
sin escuchar comandos. Agenda y exploración de red quedan fuera de esta
ejecución; cámara, Qt, núcleo y listener global son reales.
"""
import argparse
import json
from pathlib import Path
import sys
import time
import threading
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


class RegistroMacroAislada:
    """Controlador sin acceso al sistema: solo contabiliza el motor real."""
    def __init__(self):
        self._lock = threading.Lock()
        self._abiertas = set()
        self._pulsaciones = 0
    def press(self, tecla):
        with self._lock:
            self._pulsaciones += 1
            self._abiertas.add(str(tecla))
    def release(self, tecla):
        with self._lock:
            self._abiertas.discard(str(tecla))
    @property
    def abiertas(self):
        with self._lock: return set(self._abiertas)
    @property
    def pulsaciones(self):
        with self._lock: return self._pulsaciones


def preparar_macro_aislada(motor):
    registro = RegistroMacroAislada()
    motor.teclado = registro
    motor.raton = registro
    eventos = [{"tipo": "teclado_press", "tecla": "a", "retraso": .2},
               {"tipo": "teclado_release", "tecla": "a", "retraso": .2}] * 1000
    motor._db_original_sonda = motor.db
    motor.db = SimpleNamespace(cargar_macro=lambda nombre:
        (json.dumps(eventos),) if nombre == "__sonda_sin_acciones__" else None)
    return registro


class Cuaderno:
    def __init__(self, ruta):
        self.ruta = ruta
        self.inicio = time.perf_counter()
        self.fase = "arranque"
        self.eventos = []
        self.resultados = {}
        self.motivo_fin = None

    def anotar(self, evento, **datos):
        item = {"t": round(time.perf_counter() - self.inicio, 3),
                "fase": self.fase, "evento": evento, **datos}
        self.eventos.append(item)
        print(json.dumps(item, ensure_ascii=False), flush=True)

    def guardar(self, motivo, **datos):
        self.motivo_fin = motivo
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        informe = {"modo": "apagado_en_ventana_kalix", "motivo_fin": motivo,
                   "limites": ["sin acciones gestuales de ratón o teclado",
                               "sin escucha ni síntesis de voz",
                               "sin agenda ni exploración de red"],
                   "resultados": self.resultados, "eventos": self.eventos, **datos}
        temporal = self.ruta.with_suffix(".tmp")
        temporal.write_text(json.dumps(informe, ensure_ascii=False, indent=2), encoding="utf-8")
        temporal.replace(self.ruta)


def crear_ventana(cuaderno, app, solo_arranque=False, aec_biblioteca=None, macro_sin_acciones=False):
    from PyQt6.QtCore import QTimer, Qt
    from PyQt6.QtGui import QImage, QPixmap
    from PyQt6.QtWidgets import QLabel, QVBoxLayout, QWidget
    import cv2
    import kalix_window
    from kalix_neural import NeuralThread
    from gestos_camara import BucleDeGestos
    from herramientas.probar_gestos import _dibujar_pareja

    class NeuralDePrueba(NeuralThread):
        def run(self):
            # Conserva el trabajador de comandos y su cancelación reales.
            self._worker_comandos()

        def procesar_comando(self, texto, origen="voz"):
            if texto.strip().lower() != "activa los gestos":
                self.terminal_signal.emit(">>> [PRUEBA] Solo está habilitada la activación de gestos.")
                return False
            return super().procesar_comando(texto, origen)

        def _responder(self, texto_consola=None, texto_voz=None, widget=None, **opciones):
            if texto_consola or texto_voz:
                self.terminal_signal.emit(texto_consola or texto_voz)
            if widget:
                self.widget_signal.emit(*widget)

        def _h_gesto_parar(self, texto, texto_lower):
            cuaderno.anotar("puno_despachado")
            super()._h_gesto_parar(texto, texto_lower)

        def _contar(self, texto, texto_lower):
            cuaderno.anotar("intencion_sin_accion", intencion=texto)

        _h_gesto_clic = _contar
        _h_gesto_colocar_ventana = _contar
        _h_gesto_pestana_siguiente = _contar
        _h_gesto_pestana_anterior = _contar

    class VentanaDePrueba(kalix_window.KalixWindow):
        def _start_neural_engine(self):
            # La ventana original conecta las señales, HUD y trabajador.
            original = kalix_window.NeuralThread
            kalix_window.NeuralThread = NeuralDePrueba
            try:
                super()._start_neural_engine()
            finally:
                kalix_window.NeuralThread = original
            if aec_biblioteca is not None:
                sys.path.insert(0, str(Path(aec_biblioteca).resolve()))
                from audio_duplex_experimental import FuenteDuplex
                from audio_duplex_aislado import AudioDuplexAislado
                voz = self.neural.voice
                voz.salida_audio = AudioDuplexAislado(indice_microfono=voz.mic_index)
                voz.microphone = FuenteDuplex(voz.salida_audio)
                voz.UMBRAL_MULTIPLICADOR_HABLANDO = 1.
                voz.SEGUNDOS_DE_FRASE_HABLANDO = voz.SEGUNDOS_DE_FRASE_NORMAL

        def _start_scheduler(self):
            pass

        def _start_network_scanner(self):
            pass

        def _arrancar_lector_nivel(self):
            if aec_biblioteca is not None:
                super()._arrancar_lector_nivel()

        def _guardar_tamano_ventana(self):
            pass  # El guion no modifica las preferencias de tamaño.

        def _freno_de_emergencia(self):
            try:
                cuaderno.anotar("atajo_freno_recibido")
                super()._freno_de_emergencia()
                if cuaderno.fase == "freno":
                    self.comprobar_corte("freno_global")
                    self.cambiar("reposo_doble", "FRENO CORRECTO",
                                 "Abre la ACTORA. Reactivaré gestos en 8 segundos.")
            except Exception as error:
                self.terminar("error", str(error))

        def close_application(self):
            if self.cerrando:
                return
            cuaderno.anotar("cierre_solicitado")
            motivo = "cierre_anticipado"
            if cuaderno.fase == "doble" and self.sender() is self:
                cuaderno.resultados["doble_pulsacion"] = True
                motivo = "guion_completado"
            self.terminar(motivo)

        def terminar(self, motivo, error=None):
            if self.cerrando:
                return
            self.cerrando = True
            self.reloj_guion.stop()
            self._liberar_recursos()
            camara = self.neural.vision.camara
            datos = {"camara_activa_al_final": camara.activa,
                     "suscriptores_al_final": camara.suscriptores,
                     "gestos_activos_al_final": self.neural.gestos_activos,
                     "listener_activo_al_final": self.atajo_emergencia.activo,
                     "error": error}
            salida = self.neural.voice.salida_audio
            if salida is not None:
                datos["aec"] = salida.diagnostico()
                datos["limites"] = ["sin acciones gestuales de ratón o teclado",
                                    "síntesis real; sin escucha de comandos de voz",
                                    "sin agenda ni exploración de red"]
            if macro_sin_acciones:
                motor = self.neural.motor_macros
                datos["macro_activa_al_final"] = motor.reproduciendo
                datos["macro_entradas_abiertas_al_final"] = list(self.registro_macro.abiertas)
                datos["limites"].append("macro real con controladores aislados; no emite teclas ni clics")
                cuaderno.resultados["macro_liberada_al_final"] = (not motor.reproduciendo
                    and not self.registro_macro.abiertas)
            self.liberacion_final_correcta = (not camara.activa and not camara.suscriptores
                                             and not self.neural.gestos_activos
                                             and not self.atajo_emergencia.activo
                                             and (salida is None or (salida.cerrado and not salida.error)))
            cuaderno.anotar("recursos_liberados", **datos)
            cuaderno.guardar(motivo, **datos)
            self.guia.hide()
            self.hide()
            app.quit()

        def cambiar(self, fase, titulo, ayuda):
            cuaderno.fase = fase
            self.desde = time.perf_counter()
            self.titulo.setText(titulo)
            self.ayuda.setText(ayuda)
            cuaderno.anotar("paso")

        def iniciar_audio(self):
            if macro_sin_acciones and cuaderno.fase != "armar_doble" and not self.neural.motor_macros.reproduciendo:
                self.neural.motor_macros.ejecutar_macro("__sonda_sin_acciones__")
                cuaderno.anotar("macro_encargada_sin_salida_real")
            if aec_biblioteca is not None:
                from herramientas.medir_eco import FRASE_PARA_CORTAR
                self.fotogramas_audio_al_comenzar = self.neural.voice.salida_audio.fotogramas_con_salida
                self.neural.terminal_signal.emit("[KALIX]: " + FRASE_PARA_CORTAR)
                self.hilo_audio_prueba = threading.Thread(
                    target=self.neural.voice.speak_blocking,
                    args=(FRASE_PARA_CORTAR,), daemon=True)
                self.hilo_audio_prueba.start()

        def activar(self, fase):
            self.cambiar(fase, "MUESTRA LLAVE Y ACTORA",
                         "LLAVE: palma abierta y quieta. ACTORA: dedos relajados, sin puño.")
            self.neural.encolar("activa los gestos", origen="texto")

        def comprobar_corte(self, nombre):
            bucle = self.neural.bucle_gestos
            camara = self.neural.vision.camara
            correcto = (not self.neural.gestos_activos and not bucle.activo
                        and not camara.activa and not camara.suscriptores)
            cuaderno.resultados[nombre] = correcto
            cuaderno.anotar("comprobacion_corte", prueba=nombre, correcto=correcto,
                            camara_activa=camara.activa, suscriptores=camara.suscriptores)
            if aec_biblioteca is not None:
                voz = self.neural.voice
                hilo = getattr(self, "hilo_audio_prueba", None)
                if hilo and nombre != "apagado_por_puno":
                    hilo.join(timeout=2.)
                expuesto = (voz.salida_audio.fotogramas_con_salida
                            > self.fotogramas_audio_al_comenzar)
                if nombre == "apagado_por_puno":
                    # El contrato del puño es apagar SOLO gestos; la voz
                    # en curso debe continuar. El freno global sí la corta.
                    audio_correcto = expuesto and voz.is_speaking and voz.salida_audio.get_busy()
                else:
                    audio_correcto = (expuesto and not voz.is_speaking and not voz.salida_audio.get_busy()
                                      and not (hilo and hilo.is_alive()))
                cuaderno.resultados[nombre + "_audio"] = audio_correcto
                cuaderno.anotar("audio_tras_corte", correcto=audio_correcto,
                                esperado="continua" if nombre == "apagado_por_puno" else "cortado",
                                expuesto=expuesto, hilo_activo=bool(hilo and hilo.is_alive()))
            if not correcto:
                raise RuntimeError(f"No se liberaron los recursos en {nombre}")
            if macro_sin_acciones:
                if nombre == "apagado_por_puno":
                    cuaderno.resultados["macro_continua_tras_puno"] = self.neural.motor_macros.reproduciendo
                else:
                    self.neural.motor_macros.esperar_liberacion(timeout=2.)
                    cuaderno.resultados["macro_cortada_por_freno"] = not self.neural.motor_macros.reproduciendo
                    self.pulsaciones_tras_freno = self.registro_macro.pulsaciones

        def actualizar(self):
            try:
                self.avanzar()
            except Exception as error:
                cuaderno.anotar("error", detalle=str(error))
                self.terminar("error", str(error))

        def avanzar(self):
            tiempo = time.perf_counter() - self.desde
            fase = cuaderno.fase
            if tiempo > 90.:
                self.terminar("tiempo_de_espera_agotado")
                return
            if solo_arranque:
                if aec_biblioteca is None or tiempo >= 5.:
                    self.terminar("arranque_comprobado")
                return
            bucle = self.neural.bucle_gestos
            diagnostico = bucle.interprete.diagnostico if bucle else {}
            camara = self.neural.vision.camara
            self.estado.setText(
                f"Gestos: {'ACTIVOS' if self.neural.gestos_activos else 'APAGADOS'} · "
                f"Cámara: {'ABIERTA' if camara.activa else 'LIBERADA'} · "
                f"Permiso: {'SÍ' if diagnostico.get('habilitado') else 'NO'}")
            marco = camara.ultimo_fotograma(espera=0., antiguedad_maxima=2.) if camara.activa else None
            if marco is not None:
                marco = cv2.flip(marco, 1)
                # Las etiquetas proceden del intérprete real, sin segunda inferencia.
                manos = self.ultimas_manos
                _dibujar_pareja(marco, manos, diagnostico)
                rgb = cv2.cvtColor(marco, cv2.COLOR_BGR2RGB)
                imagen = QImage(rgb.data, rgb.shape[1], rgb.shape[0],
                                rgb.strides[0], QImage.Format.Format_RGB888).copy()
                self.imagen.setPixmap(QPixmap.fromImage(imagen).scaledToWidth(640))
            else:
                self.imagen.clear()
                self.imagen.setText("CÁMARA LIBERADA" if fase.startswith("reposo") else "Esperando cámara")
            if fase == "preparacion" and tiempo >= 8.:
                self.activar("armar_puno")
            elif fase.startswith("armar_") and diagnostico.get("habilitado"):
                if aec_biblioteca is not None:
                    if getattr(self, "fase_audio_encargada", None) != fase:
                        self.fase_audio_encargada = fase
                        self.ayuda.setText("Mantén LLAVE abierta y ACTORA relajada. Espera al aviso; preparo la voz.")
                        self.iniciar_audio()
                    voz = self.neural.voice
                    if voz.salida_audio.error:
                        raise RuntimeError(voz.salida_audio.error)
                    if not voz.is_playing or voz.salida_audio.fotogramas_con_salida <= self.fotogramas_audio_al_comenzar:
                        return
                cuaderno.anotar("pareja_habilitada", sesion=self.neural._sesion_gestos)
                if fase == "armar_puno":
                    self.cambiar("puno", "CIERRA LA ACTORA COMO UN PUÑO",
                                 "Mantén LLAVE abierta. Cierra toda la otra mano hasta que se apague.")
                elif fase == "armar_freno":
                    cuaderno.resultados["reactivacion_tras_puno"] = True
                    self.cambiar("freno", "PULSA EL FRENO UNA VEZ",
                                 f"Pulsa {self.atajo_emergencia.combinacion}. La ventana debe seguir abierta.")
                else:
                    cuaderno.resultados["reactivacion_tras_freno"] = True
                    self.cambiar("doble", "PULSA EL FRENO DOS VECES SEGUIDAS",
                                 f"Pulsa y suelta {self.atajo_emergencia.combinacion} dos veces en menos de 2 s.")
            elif fase == "puno" and not self.neural.gestos_activos:
                eventos = [e for e in cuaderno.eventos if e["fase"] == "puno"
                           and e["evento"] == "puno_despachado"]
                if not eventos:
                    raise RuntimeError("Los gestos se apagaron sin despachar el puño esperado")
                self.comprobar_corte("apagado_por_puno")
                self.cambiar("reposo_freno", "PUÑO CORRECTO: GESTOS APAGADOS",
                             "Abre la ACTORA. Reactivaré gestos en 8 segundos.")
            elif fase == "reposo_freno" and tiempo >= 8.:
                self.activar("armar_freno")
            elif fase == "reposo_doble" and tiempo >= 8.:
                if macro_sin_acciones:
                    cuaderno.resultados["macro_sin_pulsaciones_tardias"] = (
                        self.registro_macro.pulsaciones == self.pulsaciones_tras_freno)
                self.activar("armar_doble")

    # Registrar manos a partir de observar() en el intérprete usado por el núcleo.
    # El puente de cámara y sus tiempos permanecen intactos.
    ventana = VentanaDePrueba()
    if macro_sin_acciones:
        ventana.registro_macro = preparar_macro_aislada(ventana.neural.motor_macros)
    ventana.cerrando = False
    ventana.ultimas_manos = []
    if not ventana.atajo_emergencia.activo:
        ventana._liberar_recursos()
        raise RuntimeError("No se pudo registrar el atajo global")
    original_init = BucleDeGestos.__init__

    def iniciar_con_observacion(bucle, *args, **kwargs):
        original_init(bucle, *args, **kwargs)
        observar = bucle.interprete.observar

        def observar_y_mostrar(manos, ahora):
            salida = observar(manos, ahora)
            ventana.ultimas_manos = manos
            return salida

        bucle.interprete.observar = observar_y_mostrar

    BucleDeGestos.__init__ = iniciar_con_observacion
    ventana.guia = QWidget()
    ventana.guia.setWindowTitle("KALIX — prueba de apagado (sin clics reales)")
    ventana.guia.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
    ventana.guia.resize(720, 680)
    ventana.guia.closeEvent = lambda evento: (evento.ignore(), ventana.terminar("cerrado_por_usuario"))
    layout = QVBoxLayout(ventana.guia)
    ventana.titulo = QLabel()
    ventana.titulo.setStyleSheet("font-size: 24px; font-weight: bold;")
    ventana.ayuda = QLabel()
    ventana.ayuda.setWordWrap(True)
    ventana.ayuda.setStyleSheet("font-size: 19px;")
    ventana.imagen = QLabel()
    ventana.imagen.setMinimumHeight(420)
    ventana.estado = QLabel()
    for elemento in (ventana.titulo, ventana.ayuda, ventana.imagen, ventana.estado):
        layout.addWidget(elemento)
    ventana.cambiar("preparacion", "PRUEBA DE APAGADO Y FRENO",
                     "Empezaré en 8 segundos. Sigue las instrucciones; no se ejecutan clics reales.")
    ventana.reloj_guion = QTimer(ventana)
    ventana.reloj_guion.timeout.connect(ventana.actualizar)
    ventana.reloj_guion.start(100)
    ventana.show()
    ventana.guia.show()
    ventana.guia.raise_()
    return ventana


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--guardar", type=Path, required=True)
    parser.add_argument("--comprobar-arranque", action="store_true")
    parser.add_argument("--aec-biblioteca", type=Path,
                        help="Salida duplex experimental real durante puño/freno; sin órdenes de voz")
    parser.add_argument("--macro-sin-acciones", action="store_true",
                        help="Motor de macro real con controladores aislados: no emite teclas ni clics")
    args = parser.parse_args()
    if args.macro_sin_acciones and args.aec_biblioteca is None:
        parser.error("--macro-sin-acciones requiere --aec-biblioteca")
    if args.guardar.exists():
        parser.error("El informe ya existe; elige otro nombre")
    cuaderno = Cuaderno(args.guardar)
    from PyQt6.QtWidgets import QApplication
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    try:
        ventana = crear_ventana(cuaderno, app, args.comprobar_arranque, args.aec_biblioteca,
                               args.macro_sin_acciones)
        app.exec()
        if args.comprobar_arranque:
            return 0 if (cuaderno.motivo_fin == "arranque_comprobado"
                         and ventana.liberacion_final_correcta) else 1
        requeridos = ("apagado_por_puno", "reactivacion_tras_puno", "freno_global",
                      "reactivacion_tras_freno", "doble_pulsacion")
        if args.aec_biblioteca is not None:
            requeridos += ("apagado_por_puno_audio", "freno_global_audio")
        if args.macro_sin_acciones:
            requeridos += ("macro_continua_tras_puno", "macro_cortada_por_freno",
                           "macro_sin_pulsaciones_tardias", "macro_liberada_al_final")
        return 0 if (cuaderno.motivo_fin == "guion_completado"
                     and all(cuaderno.resultados.get(p) for p in requeridos)
                     and ventana.liberacion_final_correcta) else 1
    except Exception as error:
        cuaderno.anotar("error_arranque", detalle=str(error))
        cuaderno.guardar("error_arranque", error=str(error))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
