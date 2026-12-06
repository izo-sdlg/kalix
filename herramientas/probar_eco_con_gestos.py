"""Mide eco con el motor de voz y la cámara gestual reales en el mismo proceso.

No ejecuta transcripciones ni intenciones. Solo guarda audio con --guardar-audio.
Se conserva el volumen y la configuración actuales salvo opciones explícitas.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys
import threading
import time

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def lineas_instruccion(texto, ancho):
    import cv2
    lineas, actual = [], ""
    for palabra in texto.split():
        candidata = (actual + " " + palabra).strip()
        if actual and cv2.getTextSize(candidata, cv2.FONT_HERSHEY_SIMPLEX, .5, 1)[0][0] > ancho:
            lineas.append(actual)
            actual = palabra
        else:
            actual = candidata
    if actual:
        lineas.append(actual)
    return lineas


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--guardar", type=Path, required=True)
    parser.add_argument("--guardar-audio", type=Path,
                        help="Directorio NUEVO para WAV del micrófono y MP3 TTS locales; optativo")
    parser.add_argument("--aec-biblioteca", type=Path,
                        help="Sonda EXPERIMENTAL duplex WebRTC; carpeta aislada con pywebrtc_audio")
    parser.add_argument("--stt-crudo-validado", action="store_true",
                        help="LABORATORIO: releer PCM crudo solo tras aceptar intervención residual")
    parser.add_argument("--en-gracia", action="store_true",
                        help="Pedir las frases justo después de terminar la voz")
    parser.add_argument("--frases", type=int, default=3)
    parser.add_argument("--etiqueta", default="altavoces-con-gestos")
    parser.add_argument("--arranque", type=float, default=8.)
    parser.add_argument("--precargar", action="store_true")
    parser.add_argument("--sin-gestos", action="store_true",
                        help="Control de voz en otro proceso, sin abrir cámara ni cargar MediaPipe")
    parser.add_argument("--multiplicador", type=float, default=None,
                        help="Puerta de energía durante voz propia, solo en esta instancia")
    parser.add_argument("--interrupcion", action="store_true",
                        help="Seis intentos de interrumpir con una frase indicada en pantalla")
    parser.add_argument("--orden", action="append",
                        help="Frase de interrupción personalizada; repetir para un guion de preguntas/órdenes")
    parser.add_argument("--intentos", type=int, default=6)
    args = parser.parse_args()
    if args.stt_crudo_validado and args.aec_biblioteca is None:
        parser.error("--stt-crudo-validado requiere --aec-biblioteca")
    if args.en_gracia and not args.interrupcion:
        parser.error("--en-gracia requiere --interrupcion")
    if args.orden:
        if not args.interrupcion or any(not texto.strip() for texto in args.orden):
            parser.error("--orden requiere --interrupcion y frases no vacías")
        args.intentos = len(args.orden)
        args.guion_interrupcion = [("orden", texto) for texto in args.orden]
    if args.guardar.exists():
        parser.error("El informe ya existe; elige un nombre nuevo")
    if args.guardar_audio is not None and args.guardar_audio.exists():
        parser.error("El directorio de audio ya existe; elige uno nuevo")
    args.umbral = args.volumen = None
    args.cancelado = False
    args.semilla = None

    import cv2
    import numpy as np
    from herramientas import medir_eco as eco
    from herramientas.probar_gestos import _dibujar_pareja
    from gestos_camara import BucleDeGestos
    from gestos_engine import InterpreteDeGestos
    from vision_engine import CamaraCompartida

    if not 1 <= args.frases <= len(eco.FRASES_LARGAS):
        parser.error(f"--frases debe estar entre 1 y {len(eco.FRASES_LARGAS)}")
    if args.intentos < 1:
        parser.error("--intentos debe ser al menos 1")
    if args.multiplicador is not None and not 1 <= args.multiplicador <= 10:
        parser.error("--multiplicador debe estar entre 1 y 10")
    lock = threading.Lock()
    conteos = Counter()
    intenciones = []
    tiempos_habla = []
    decisiones_eco = []
    capturas_energia = []
    ultimas_manos = []
    error = None
    voz = escucha = bucle = hilo = None
    registro_audio = None
    audio_duplex = None
    config = None
    tramos = []
    rondas = []
    indicaciones = []
    relecturas_duplex = []
    instruccion = {}
    camara = CamaraCompartida()
    inicio = time.perf_counter()

    class InterpreteObservado(InterpreteDeGestos):
        def observar(self, manos, ahora):
            nonlocal ultimas_manos
            salida = super().observar(manos, ahora)
            with lock:
                ultimas_manos = manos
                conteos["inferencias"] += 1
                conteos["con_manos"] += bool(manos)
                conteos["con_permiso"] += bool(self.diagnostico.get("habilitado"))
                if voz.is_playing:
                    conteos["durante_reproduccion"] += 1
                    conteos["con_permiso_durante_reproduccion"] += bool(self.diagnostico.get("habilitado"))
            return salida

    def contar_intencion(intencion):
        with lock:
            intenciones.append({"t": round(time.perf_counter() - inicio, 3), "intencion": intencion})

    def ejecutar_eco():
        nonlocal error, tramos, rondas
        try:
            if args.interrupcion:
                rondas = eco.modo_interrupcion(args, voz, escucha, juez,
                                               esperar_inicio=False, al_guiar=guiar)
            else:
                tramos = eco.modo_falsos(args, voz, escucha, esperar_inicio=False)
        except Exception as fallo:
            error = str(fallo)

    def guiar(fase, numero, total, orden):
        nonlocal instruccion
        instruccion = {"fase": fase, "numero": numero, "total": total,
                       "orden": orden, "t": time.time()}
        indicaciones.append(instruccion)

    try:
        voz, config, juez = eco.motor_real(args)
        if voz is None:
            raise RuntimeError("La voz está desactivada; no se puede medir eco")
        if args.aec_biblioteca is not None:
            sys.path.insert(0, str(args.aec_biblioteca.resolve()))
            from audio_duplex_experimental import FuenteDuplex
            from audio_duplex_aislado import AudioDuplexAislado
            audio_duplex = AudioDuplexAislado(
                indice_microfono=getattr(voz, "mic_index", None),
                directorio_registro=args.guardar_audio)
            voz.salida_audio = audio_duplex
            voz.microphone = FuenteDuplex(audio_duplex)
            voz.stt_duplex_crudo_experimental = args.stt_crudo_validado
            voz.registrar_stt_duplex = relecturas_duplex.append
            # El AEC actúa antes de la puerta. Comparar comodidad con el
            # umbral normal del Panel, sin persistir ninguna preferencia.
            voz.UMBRAL_MULTIPLICADOR_HABLANDO = (args.multiplicador
                                               if args.multiplicador is not None else 1.)
            voz.SEGUNDOS_DE_FRASE_HABLANDO = voz.SEGUNDOS_DE_FRASE_NORMAL
            print("[PRUEBA] AEC EXPERIMENTAL continuo; puerta sobre audio residual", flush=True)
        parar_audio = voz.stop_audio
        def parar_y_sellar():
            resultado = parar_audio()
            voz.ultimo_corte_sonda = time.time()
            return resultado
        voz.stop_audio = parar_y_sellar
        print(eco.cabecera(args, voz, config), flush=True)
        if args.guardar_audio is not None:
            from herramientas.registro_audio_eco import RegistroAudioEco
            registro_audio = RegistroAudioEco(args.guardar_audio)
            registro_audio.conectar(voz)
            print(f"[PRUEBA] Guardando audio LOCAL en {args.guardar_audio}", flush=True)
        escuchar_audio = voz.recognizer.listen

        def escuchar_y_anotar(*entrada, **opciones):
            registro = {"desde": time.time(), "umbral": voz.recognizer.energy_threshold,
                        "voz_hablando_al_iniciar": voz.is_speaking,
                        "voz_reproduciendo_al_iniciar": voz.is_playing}
            try:
                audio = escuchar_audio(*entrada, **opciones)
                registro["segundos_audio"] = len(audio.frame_data) / (audio.sample_rate * audio.sample_width)
                return audio
            finally:
                registro["hasta"] = time.time()
                capturas_energia.append(registro)

        voz.recognizer.listen = escuchar_y_anotar
        filtrar_eco = voz._es_eco

        def filtrar_y_anotar(escuchado, guion, minimo):
            resultado = filtrar_eco(escuchado, guion, minimo)
            decisiones_eco.append({"t": time.time(), "escuchado": escuchado, "guion": guion,
                                   "contencion_minima": minimo, "descartado": resultado})
            return resultado

        voz._es_eco = filtrar_y_anotar
        registrar_habla = voz._apuntar_lo_dicho

        def anotar_reproduccion(texto, desde, hasta, gracia):
            registrar_habla(texto, desde, hasta, gracia)
            tiempos_habla.append({"desde": desde, "hasta": hasta,
                                  "segundos": hasta - desde, "gracia": gracia})

        voz._apuntar_lo_dicho = anotar_reproduccion
        if not args.sin_gestos:
            bucle = BucleDeGestos(camara, contar_intencion,
                                 interprete=InterpreteObservado(exigir_candado=True))
            bucle.arrancar()
        escucha = eco.Escucha(voz)
        escucha.arrancar()
        preparado = time.perf_counter()
        espera_desde = preparado
        mientras_habla = False
        while True:
            if audio_duplex is not None and audio_duplex.error:
                raise RuntimeError(audio_duplex.error)
            diagnostico = bucle.interprete.diagnostico if bucle else {}
            if camara.error or (bucle and (bucle.error or not bucle.activo)):
                raise RuntimeError(camara.error or bucle.error or "El detector gestual se detuvo")
            if bucle:
                marco = camara.ultimo_fotograma(espera=.1, antiguedad_maxima=2.)
                if marco is None:
                    raise RuntimeError("La cámara no da fotogramas recientes")
                marco = cv2.flip(marco, 1)
            else:
                marco = np.zeros((480, 640, 3), dtype=np.uint8)
            with lock:
                manos = list(ultimas_manos)
                inferencias = conteos["durante_reproduccion"]
            _dibujar_pareja(marco, manos, diagnostico)
            if hilo is None:
                titulo = "CONTROL SIN GESTOS - PREPARANDO VOZ" if args.sin_gestos else "PREPARA LLAVE Y ACTORA - DEDOS SEPARADOS"
                if (args.sin_gestos or diagnostico.get("habilitado")) and time.perf_counter() - preparado >= args.arranque:
                    hilo = threading.Thread(target=ejecutar_eco, name="medicion-eco")
                    hilo.start()
                    mientras_habla = True
                elif time.perf_counter() - espera_desde > 90.:
                    raise RuntimeError("No se habilitó la pareja de manos para empezar")
            else:
                titulo = "SILENCIO - ESCUCHA SIN HABLAR NI PELLIZCAR"
                if args.interrupcion:
                    if instruccion.get("fase") == "pedir":
                        import unicodedata
                        orden = unicodedata.normalize("NFKD", instruccion["orden"]).encode("ascii", "ignore").decode()
                        titulo = f"[{instruccion['numero']}/{instruccion['total']}] DI AHORA: {orden.upper()}"
                    else:
                        titulo = "ESPERA AL AVISO DI AHORA - NO HABLES TODAVIA"
            lineas = lineas_instruccion(titulo, marco.shape[1] - 24)
            for numero_linea, linea in enumerate(lineas):
                cv2.putText(marco, linea, (12, 32 + numero_linea * 24),
                            cv2.FONT_HERSHEY_SIMPLEX, .5, (0, 255, 0), 1)
            cv2.putText(marco, f"Inferencias mientras suena la voz: {inferencias}",
                        (12, 38 + len(lineas) * 24),
                        cv2.FONT_HERSHEY_SIMPLEX, .5, (0, 255, 0), 1)
            cv2.imshow("KALIX - eco con gestos reales (ESC salir)", marco)
            if cv2.waitKey(100) & 0xff == 27:
                args.cancelado = True
                raise RuntimeError("Toma cerrada por el usuario")
            if mientras_habla and not hilo.is_alive():
                break
    except Exception as fallo:
        error = str(fallo)
        args.cancelado = True
        print(f"[PRUEBA] {error}", flush=True)
    finally:
        if voz is not None:
            if args.cancelado:
                voz.stop_audio()
            voz.cancelar_escucha()
        if hilo:
            hilo.join(timeout=20.)
        if escucha:
            escucha.detener()
        if bucle:
            bucle.parar()
        if voz is not None:
            voz.shutdown()
        cv2.destroyAllWindows()
    resumen = (eco.resumen_interrupcion(rondas, con_segunda_pasada=bool(voz and voz.comprobar_orden))
               if args.interrupcion else eco.resumen_falsos(tramos))
    segundos_reales = sum(t["segundos"] for t in tiempos_habla)
    registros = []
    for tramo in tramos:
        registros.append({**tramo, "durante": [vars(c) for c in tramo["durante"]],
                          "despues": [vars(c) for c in tramo["despues"]]})
    esperadas = args.intentos if args.interrupcion else args.frases
    valida = (not error and not args.cancelado and len(tiempos_habla) == esperadas
              and segundos_reales > 0 and (args.sin_gestos or conteos["durante_reproduccion"] > 0)
              and not camara.activa and not camara.suscriptores and not (bucle and bucle.activo)
              and not (hilo and hilo.is_alive())
              and escucha._hilo is not None and not escucha._hilo.is_alive()
              and bool(escucha.llamadas))
    if audio_duplex is not None:
        valida = (valida and audio_duplex.cerrado and not audio_duplex.error
                  and audio_duplex.fotogramas_con_salida > 0)
    informe = {"modo": "eco_con_gestos_reales_sin_acciones" if not args.sin_gestos else "eco_control_sin_gestos",
               "carga_gestos": not args.sin_gestos, "mediapipe_cargado": "mediapipe" in sys.modules,
               "etiqueta": args.etiqueta,
               "prueba": "interrupcion" if args.interrupcion else "eco",
               "valida": valida, "error": error, "cancelada": args.cancelado,
               "duracion": time.perf_counter() - inicio,
               "condiciones": eco.cabecera(args, voz, config) if voz is not None else None,
               "resumen": resumen, "tramos": registros, "reproducciones": tiempos_habla,
               "rondas": rondas, "indicaciones": indicaciones,
               "segundos_reproduccion": segundos_reales, "gestos": dict(conteos),
               "intenciones_solo_contadas": intenciones,
               "llamadas_escucha": list(escucha.llamadas) if escucha else [],
               "decisiones_eco": decisiones_eco, "capturas_energia": capturas_energia,
               "audio_local": list(registro_audio.registros) if registro_audio else [],
               "audio_microfono": "residual_aec" if audio_duplex else "crudo",
               "stt_crudo_validado_experimental": args.stt_crudo_validado,
               "preguntas_en_gracia": args.en_gracia,
               "relecturas_duplex": relecturas_duplex,
               "aec": audio_duplex.diagnostico() if audio_duplex else None,
               "camara_activa_al_final": camara.activa,
               "suscriptores_al_final": camara.suscriptores,
               "bucle_gestos_activo_al_final": bool(bucle and bucle.activo),
               "hilo_eco_activo_al_final": bool(hilo and hilo.is_alive()),
               "escucha_activa_al_final": bool(escucha and escucha._hilo and escucha._hilo.is_alive())}
    args.guardar.parent.mkdir(parents=True, exist_ok=True)
    args.guardar.write_text(json.dumps(informe, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"valida": valida, "error": error, "resumen": resumen,
                      "segundos_reproduccion": segundos_reales, "gestos": dict(conteos)},
                     ensure_ascii=False, indent=2), flush=True)
    return 0 if valida else 1


if __name__ == "__main__":
    raise SystemExit(main())
