"""Ventana/núcleo/escucha reales; respuestas controladas, sin acciones externas."""
import argparse
import json
from pathlib import Path
import sys
import threading
import time

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--guardar", type=Path, required=True)
    parser.add_argument("--aec-biblioteca", type=Path, required=True)
    parser.add_argument("--solo-palabra", action="store_true",
                        help="Solo llamada Hey Kalix y cancelación del turno; no cambia preferencias")
    parser.add_argument("--cierre-palabra", action="store_true",
                        help="Dos avisos: Hey Kalix sola y seguida de qué hora es")
    parser.add_argument("--modelo-palabra", default="hey_kalix",
                        choices=("hey_kalix", "hey_jarvis"),
                        help="hey_jarvis conserva únicamente la comparación histórica")
    parser.add_argument("--umbral-palabra", type=float, default=0.5,
                        help="Umbral temporal de la sonda, sin guardarlo en preferencias")
    parser.add_argument("--palabra-pareada", action="store_true",
                        help="Experimental: modelos separados de crudo/residual del mismo stream")
    parser.add_argument("--guardar-audio", type=Path,
                        help="Carpeta NUEVA para streams crudo/referencia/residual locales")
    args = parser.parse_args()
    if args.cierre_palabra or (args.solo_palabra and args.modelo_palabra == "hey_kalix"):
        parser.error("Hey Kalix fue retirado por el usuario. Usar la conversación normal sin --solo-palabra.")
    if args.cierre_palabra:
        args.solo_palabra = True
        if args.modelo_palabra != "hey_kalix":
            parser.error("--cierre-palabra requiere hey_kalix")
    if not 0 < args.umbral_palabra <= 1:
        parser.error("El umbral de palabra debe estar entre 0 (excluido) y 1")
    if args.palabra_pareada and not args.solo_palabra:
        parser.error("--palabra-pareada requiere --solo-palabra")
    if args.palabra_pareada and args.modelo_palabra != "hey_jarvis":
        parser.error("La variante acústica pareada requiere --modelo-palabra hey_jarvis")
    if args.guardar.exists():
        parser.error("El informe ya existe")
    if args.guardar_audio is not None and args.guardar_audio.exists():
        parser.error("La carpeta de audio ya existe")
    from audio_duplex_config import configurar_arranque
    configurar_arranque(args.aec_biblioteca, directorio_registro=args.guardar_audio)
    from PyQt6.QtCore import QTimer, Qt
    from PyQt6.QtWidgets import QApplication, QLabel, QVBoxLayout, QWidget
    import kalix_window
    from kalix_neural import NeuralThread
    from herramientas.medir_eco import FRASE_PARA_CORTAR
    detector = None
    if args.solo_palabra and args.modelo_palabra == "hey_jarvis":
        from wake_word import DetectorPalabraClave, DetectorPalabraClavePareado
        clase_detector = DetectorPalabraClavePareado if args.palabra_pareada else DetectorPalabraClave
        detector = clase_detector(modelo="hey_jarvis", umbral=args.umbral_palabra)
        if detector.cargar() is None:
            raise RuntimeError("No está disponible el detector real hey_jarvis")

    eventos = []
    resultados = {}
    puntuaciones_palabra = []
    lock = threading.Lock()
    inicio = time.monotonic()
    fase = "preparacion"
    tardia = threading.Event()

    def anotar(evento, **datos):
        registro = {"t": time.monotonic()-inicio, "fase": fase, "evento": evento, **datos}
        with lock:
            eventos.append(registro)
        print(json.dumps(registro, ensure_ascii=False), flush=True)

    if detector is not None:
        metodo_detector = "escuchar_pareado" if args.palabra_pareada else "escuchar"
        escuchar_original = getattr(detector, metodo_detector)
        def escuchar_registrado(*pcm):
            reconocido = escuchar_original(*pcm)
            registro = {"t": time.monotonic()-inicio,
                "puntuacion": float(detector.ultima_puntuacion),
                "reconocido": bool(reconocido)}
            if args.palabra_pareada:
                registro.update(crudo=float(detector.crudo.ultima_puntuacion),
                                residual=float(detector.residual.ultima_puntuacion))
            puntuaciones_palabra.append(registro)
            return reconocido
        setattr(detector, metodo_detector, escuchar_registrado)

    class NeuralControlado(NeuralThread):
        def __init__(self):
            super().__init__()
            if detector is not None:
                self.voice._detector_palabra = detector
                self.voice.palabra_clave_activa = True
                self.voice._palabra_por_texto = False
            elif args.solo_palabra:
                self.voice.palabra_clave_activa = True
                self.voice._palabra_por_texto = True
                self.voice._detector_palabra = None
        def _guardar_conversacion_si_permitida(self, *args):
            pass

        def encolar(self, texto, origen="voz"):
            antes = self._turno
            resultado = super().encolar(texto, origen)
            if texto:
                anotar("entrada", texto=str(texto), origen=origen,
                       interrumpio=bool(getattr(texto, "interrumpio", False)),
                       turno_antes=antes, turno_despues=self._turno,
                       encolado=resultado is not None)
                if origen == "voz" and getattr(texto, "interrumpio", False):
                    resultados["turno_invalidado"] = self._turno > antes
            return resultado

        def procesar_comando(self, texto, origen="voz"):
            # Ninguna transcripción puede llegar a los handlers de apps,
            # archivos, macros, teclado o ratón del producto.
            if texto == "prueba respuesta larga" and origen == "texto":
                anotar("respuesta_anterior")
                self._responder("[KALIX]: " + FRASE_PARA_CORTAR)
                turno_anterior = self._turno
                def devolver_tarde():
                    tardia.wait(25.)
                    anotar("resultado_tardio_generado", vigente=self._turno_vigente(turno_anterior))
                    return "Esta respuesta anterior no debe volver a sonar."
                self._trabajo_en_turno(devolver_tarde,
                    lambda respuesta: (anotar("resultado_tardio_publicado"), self._responder(respuesta)))
                return True
            if origen == "voz" and "hora" in texto.lower():
                resultados["pregunta_recibida"] = True
                anotar("respuesta_nueva")
                self._responder("[KALIX]: Recibí tu nueva pregunta. La respuesta anterior quedó cancelada.")
                tardia.set()
                return True
            if texto == "prueba corte" and origen == "texto":
                anotar("respuesta_para_cortar")
                self._responder("[KALIX]: " + FRASE_PARA_CORTAR)
                return True
            anotar("texto_sin_accion", texto=str(texto), origen=origen)
            return False

        def cancelar_en_curso(self):
            super().cancelar_en_curso()
            if fase == "pedir_palabra" and not terminado:
                resultados["palabra_cancela_turno"] = True
                tardia.set()
            if fase == "pedir_palabra_orden" and not terminado:
                resultados["palabra_orden_cancela"] = True
            if fase == "pedir_corte" and not terminado:
                resultados["corte_neural"] = True
            anotar("cancelacion_neural")

        def _contar_gesto(self, texto, texto_lower):
            anotar("gesto_sin_accion", texto=texto)
        _h_gesto_clic = _contar_gesto
        _h_gesto_colocar_ventana = _contar_gesto
        _h_gesto_pestana_siguiente = _contar_gesto
        _h_gesto_pestana_anterior = _contar_gesto

    app = QApplication([sys.argv[0]])
    app.setQuitOnLastWindowClosed(False)

    class VentanaControlada(kalix_window.KalixWindow):
        def _start_neural_engine(self):
            original = kalix_window.NeuralThread
            kalix_window.NeuralThread = NeuralControlado
            try:
                super()._start_neural_engine()
            finally:
                kalix_window.NeuralThread = original
        def _start_scheduler(self): pass
        def _start_network_scanner(self): pass
        def _guardar_tamano_ventana(self): pass
        def close_application(self): terminar("cerrado_por_usuario")

    ventana = None
    terminado = False
    guia = QWidget()
    guia.setWindowTitle("KALIX — conversación controlada")
    guia.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
    guia.resize(650, 170)
    layout = QVBoxLayout(guia)
    titulo = QLabel("PREPARANDO AUDIO Y ESCUCHA")
    titulo.setStyleSheet("font-size: 24px; font-weight: bold;")
    ayuda = QLabel("Espera. No se ejecutan acciones en otras aplicaciones.")
    ayuda.setWordWrap(True)
    ayuda.setStyleSheet("font-size: 18px;")
    layout.addWidget(titulo)
    layout.addWidget(ayuda)

    def terminar(motivo):
        nonlocal terminado
        if terminado: return
        terminado = True
        reloj.stop()
        tardia.set()
        datos = {}
        if ventana is not None:
            lector = getattr(ventana, "lector_nivel", None)
            datos["lector_orbe_disponible"] = bool(lector and lector.disponible)
            ventana._liberar_recursos()
            voz = ventana.neural.voice
            datos["aec"] = voz.salida_audio.diagnostico()
            datos["escucha_activa_al_final"] = ventana.neural.isRunning()
            datos["camara_activa_al_final"] = ventana.neural.vision.camara.activa
            datos["listener_activo_al_final"] = ventana.atajo_emergencia.activo
        with lock:
            publicados = any(e["evento"] == "resultado_tardio_publicado" for e in eventos)
            generado_caduco = any(e["evento"] == "resultado_tardio_generado"
                                 and e.get("vigente") is False for e in eventos)
        resultados["respuesta_tardia_descartada"] = generado_caduco and not publicados
        informe = {"modo": "conversacion_controlada_en_ventana", "motivo_fin": motivo,
            "palabra_clave_temporal": args.solo_palabra,
            "cierre_palabra": args.cierre_palabra,
            "modelo_palabra_temporal": args.modelo_palabra if args.solo_palabra else None,
            "umbral_palabra_temporal": args.umbral_palabra if args.solo_palabra else None,
            "palabra_pareada_temporal": args.palabra_pareada,
            "limites": ["sin acciones externas", "sin IA remota ni guardado de conversación",
                        "sin agenda ni exploración de red",
                        "audio local optativo" if args.guardar_audio else "sin grabación de audio"],
            "resultados": resultados, "eventos": eventos,
            "puntuaciones_palabra": puntuaciones_palabra, **datos}
        args.guardar.parent.mkdir(parents=True, exist_ok=True)
        args.guardar.write_text(json.dumps(informe, ensure_ascii=False, indent=2), encoding="utf-8")
        guia.hide()
        if ventana: ventana.hide()
        app.quit()

    guia.closeEvent = lambda evento: (evento.ignore(), terminar("cerrado_por_usuario"))
    desde_fase = time.monotonic()
    def cambiar(nueva, texto, instruccion):
        nonlocal fase, desde_fase
        fase = nueva
        desde_fase = time.monotonic()
        titulo.setText(texto)
        ayuda.setText(instruccion)
        anotar("fase")

    def avanzar():
        try:
            voz = ventana.neural.voice
            salida = voz.salida_audio
            if salida.error:
                anotar("error_audio", detalle=salida.error)
                terminar("error_audio")
                return
            if time.monotonic()-inicio > 125:
                terminar("tiempo_agotado")
                return
            transcurrido = time.monotonic()-desde_fase
            if fase == "preparacion" and transcurrido > 8:
                ventana.neural.encolar("prueba respuesta larga", origen="texto")
                cambiar("esperar_voz", "ESPERA A LA VOZ", "Observa las palabras de la ventana y el orbe.")
            elif fase == "esperar_voz" and voz.is_playing and salida.fotogramas_con_salida > 0:
                cambiar("esperar_aviso", "ESCUCHA UN MOMENTO", "Mantente en tu posición habitual.")
            elif fase == "esperar_aviso" and transcurrido > 2:
                if args.solo_palabra:
                    nombre = "HEY KALIX" if args.modelo_palabra == "hey_kalix" else "HEY JARVIS"
                    cambiar("pedir_palabra", f"DI AHORA: {nombre}", "Solo esas palabras, una vez y voz normal. Después guarda silencio.")
                else:
                    cambiar("pedir_pregunta", "DI AHORA: QUÉ HORA ES", "Una vez, voz normal. Debe cancelar la respuesta anterior.")
            elif fase == "pedir_palabra" and resultados.get("palabra_cancela_turno"):
                cambiar("comprobar_reinicio", "PALABRA RECIBIDA", "Guarda silencio; la respuesta anterior no debe volver a sonar.")
            elif fase == "pedir_palabra" and transcurrido > 12:
                terminar("palabra_no_detectada")
            elif fase == "esperar_segunda_voz" and voz.is_playing:
                cambiar("aviso_segunda_palabra", "ESCUCHA UN MOMENTO", "Falta solo la llamada con pregunta.")
            elif fase == "aviso_segunda_palabra" and transcurrido > 2:
                cambiar("pedir_palabra_orden", "DI AHORA: HEY KALIX, QUÉ HORA ES",
                        "Una sola vez, voz normal. La llamada debe cortar y conservar la pregunta.")
            elif fase == "pedir_palabra_orden" and resultados.get("pregunta_recibida"):
                cambiar("respuesta_segunda_palabra", "PREGUNTA RECIBIDA",
                        "Escucha la respuesta breve y después guarda silencio.")
            elif fase == "pedir_palabra_orden" and transcurrido > 15:
                terminar("palabra_orden_no_detectada")
            elif fase == "respuesta_segunda_palabra" and transcurrido > 8 and not voz.is_speaking:
                cambiar("comprobar_reinicio", "COMPROBACIÓN FINAL", "La respuesta anterior no debe volver a sonar.")
            elif fase == "pedir_pregunta" and resultados.get("pregunta_recibida"):
                cambiar("respuesta_nueva", "ESCUCHA LA RESPUESTA NUEVA", "La anterior no debe volver a sonar.")
            elif fase == "respuesta_nueva" and transcurrido > 10 and not voz.is_speaking:
                ventana.neural.encolar("prueba corte", origen="texto")
                cambiar("esperar_corte", "ESPERA A LA VOZ", "Después aparecerá el aviso para decir «para».")
            elif fase == "esperar_corte" and voz.is_playing:
                cambiar("aviso_corte", "ESCUCHA UN MOMENTO", "No hables aún.")
            elif fase == "aviso_corte" and transcurrido > 2:
                cambiar("pedir_corte", "DI AHORA: PARA", "Una vez y con voz normal.")
            elif fase == "pedir_corte" and resultados.get("corte_neural"):
                cambiar("comprobar_reinicio", "CORTE RECIBIDO", "Guarda silencio; comprobaré que no vuelve a hablar.")
            elif fase == "comprobar_reinicio" and transcurrido > 5:
                resultados["voz_no_reiniciada"] = not voz.is_speaking and not salida.get_busy()
                if args.cierre_palabra and not resultados.get("segunda_palabra_iniciada"):
                    resultados["voz_no_reiniciada_primera"] = resultados["voz_no_reiniciada"]
                    resultados["segunda_palabra_iniciada"] = True
                    ventana.neural.encolar("prueba corte", origen="texto")
                    cambiar("esperar_segunda_voz", "ESPERA A LA SEGUNDA VOZ", "Después aparecerá el último aviso.")
                    return
                terminar("guion_completado")
        except Exception as error:
            anotar("error", detalle=str(error))
            terminar("error")

    reloj = QTimer()
    reloj.timeout.connect(avanzar)
    try:
        ventana = VentanaControlada()
        ventana.neural.voice._cargar_whisper()
        ventana.show()
        guia.show()
        reloj.start(100)
        app.exec()
    except Exception as error:
        anotar("error_arranque", detalle=str(error))
        terminar("error_arranque")
        return 2
    requeridos = (("palabra_cancela_turno", "respuesta_tardia_descartada", "voz_no_reiniciada")
                  if args.solo_palabra else ("turno_invalidado", "pregunta_recibida",
                  "corte_neural", "respuesta_tardia_descartada", "voz_no_reiniciada"))
    if args.cierre_palabra:
        requeridos += ("voz_no_reiniciada_primera", "palabra_orden_cancela", "pregunta_recibida")
    return 0 if all(resultados.get(k) for k in requeridos) else 1


if __name__ == "__main__":
    raise SystemExit(main())
