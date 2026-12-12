"""Entrada ligera: Windows spawn/freeze antes de importar ventana y modelos."""
import multiprocessing
import sys


def main():
    multiprocessing.freeze_support()
    if "--comprobar-paquete" in sys.argv:
        import argparse
        import json
        from pathlib import Path
        parser = argparse.ArgumentParser()
        parser.add_argument("--comprobar-paquete", action="store_true")
        parser.add_argument("--guardar-diagnostico", required=True, type=Path)
        args = parser.parse_args()
        args.guardar_diagnostico.parent.mkdir(parents=True, exist_ok=True)
        resultado = {"empaquetado": bool(getattr(sys, "frozen", False)),
                     "errores": [], "comprobaciones": {}}
        import importlib
        for nombre in ("kalix_window", "kalix_settings", "gestos_camara",
                       "mediapipe", "faster_whisper", "chromadb", "pyaudio"):
            try:
                importlib.import_module(nombre)
                resultado["comprobaciones"][nombre] = True
            except Exception as error:
                resultado["errores"].append(f"{nombre}: {type(error).__name__}: {error}")
        try:
            from PyQt6.QtWidgets import QApplication, QWidget
            aplicacion = QApplication.instance() or QApplication(["KALIX comprobar"])
            widget = QWidget()
            aplicacion.processEvents()
            widget.close()
            resultado["comprobaciones"]["qt_plataforma"] = True
            from herramientas.comprobar_isla_empaquetada import comprobar_isla
            comprobar_isla(aplicacion, args.guardar_diagnostico.parent)
            resultado["comprobaciones"]["isla_integrada"] = True
        except Exception as error:
            resultado["errores"].append(f"Qt/isla: {type(error).__name__}: {error}")
        try:
            import numpy as np
            from faster_whisper.vad import get_vad_model
            probabilidades = get_vad_model()(np.zeros(512, dtype=np.float32))
            if probabilidades.size != 1 or not np.isfinite(probabilidades).all():
                raise RuntimeError("El detector de voz no devolvió una probabilidad válida")
            resultado["comprobaciones"]["whisper_vad_nativo"] = True
        except Exception as error:
            resultado["errores"].append(f"Whisper VAD: {type(error).__name__}: {error}")
        try:
            import tempfile
            from voz_local import generar_audio_local, generar_daniela
            from audio_duplex_experimental import decodificar
            from time import monotonic
            with tempfile.TemporaryDirectory(dir=args.guardar_diagnostico.parent) as carpeta:
                ruta = Path(carpeta) / "voz.mp3"
                nombre = generar_audio_local("Prueba de voz de Kalix.", ruta)
                pcm = decodificar(ruta)
                if len(pcm) < 512:
                    raise RuntimeError("La voz local no generó audio suficiente")
                resultado["comprobaciones"]["voz_local_nativa"] = nombre
                resultado["comprobaciones"]["voz_local_muestras"] = len(pcm)
                inicio = monotonic()
                generar_daniela("Hola. Ya estoy lista para ayudarte.", ruta)
                if len(decodificar(ruta)) < 512:
                    raise RuntimeError("Daniela no generó audio suficiente")
                resultado["comprobaciones"]["daniela_local_s"] = round(monotonic() - inicio, 3)
        except Exception as error:
            resultado["errores"].append(f"Voz local: {type(error).__name__}: {error}")
        try:
            from kalix_paths import project_root
            import sys as sistema
            raiz = project_root()
            modelo = raiz / "modelos/gesture_recognizer.task"
            if not modelo.is_file():
                raise FileNotFoundError("Falta gesture_recognizer.task")
            resultado["comprobaciones"]["modelo_gestos"] = True
            from gestos_engine import InterpreteDeGestos
            resultado["comprobaciones"]["configuracion_gestos"] = InterpreteDeGestos(exigir_candado=True).configuracion()
            from gestos_camara import BucleDeGestos
            detector = BucleDeGestos(camara=None, al_emitir=lambda *a: None)._crear_detector()
            detector.close()
            resultado["comprobaciones"]["detector_gestos_nativo"] = True
            biblioteca = raiz / "kalix_backups/aec_laboratorio/pywebrtc_0_2_0"
            sistema.path.insert(0, str(biblioteca))
            importlib.import_module("pywebrtc_audio")
            resultado["comprobaciones"]["aec_nativo"] = True
            from audio_duplex_aislado import AudioDuplexAislado
            audio = AudioDuplexAislado(simulado=True)
            audio.close()
            diagnostico = audio.diagnostico()
            resultado["comprobaciones"]["audio_spawn"] = diagnostico
            if diagnostico["error"] or diagnostico["proceso_activo"]:
                raise RuntimeError("El dueño aislado no cerró correctamente")
        except Exception as error:
            resultado["errores"].append(f"recursos/audio: {type(error).__name__}: {error}")
        args.guardar_diagnostico.parent.mkdir(parents=True, exist_ok=True)
        args.guardar_diagnostico.write_text(
            json.dumps(resultado, ensure_ascii=False, indent=2), encoding="utf-8")
        return 1 if resultado["errores"] else 0
    if "--comprobar-audio-aislado" in sys.argv:
        import json
        from audio_duplex_aislado import AudioDuplexAislado
        audio = AudioDuplexAislado(simulado=True)
        audio.close()
        print(json.dumps(audio.diagnostico(), ensure_ascii=False))
        return 0
    import argparse
    import os
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--aec-biblioteca")
    parser.add_argument("--mostrar", action="store_true")
    parser.add_argument("--animar-entrada", action="store_true")
    parser.add_argument("--escena-entrada-aplausos", type=int)
    acciones = parser.add_mutually_exclusive_group()
    acciones.add_argument("--alternar", action="store_true")
    acciones.add_argument("--atajo", action="store_true")
    acciones.add_argument("--activar-atajo", action="store_true")
    acciones.add_argument("--desactivar-atajo", action="store_true")
    acciones.add_argument("--estado-atajo", action="store_true")
    opciones, restantes = parser.parse_known_args(sys.argv[1:])
    import kalix_aplausos
    if opciones.escena_entrada_aplausos is not None:
        from disenos.isla.escena_aplausos import mostrar_entrada_independiente
        return mostrar_entrada_independiente(opciones.escena_entrada_aplausos)
    if opciones.alternar:
        kalix_aplausos.alternar_kalix()
        return 0
    if opciones.atajo:
        return kalix_aplausos.escuchar_atajo()
    if opciones.activar_atajo or opciones.desactivar_atajo:
        kalix_aplausos.configurar_atajo(opciones.activar_atajo)
        return 0
    if opciones.estado_atajo:
        return 0 if kalix_aplausos.atajo_activo() else 2

    if opciones.aec_biblioteca:
        from audio_duplex_config import configurar_arranque
        configurar_arranque(opciones.aec_biblioteca)
    animar_entrada = opciones.animar_entrada or os.environ.pop("KALIX_ENTRADA_APLAUSOS", "") == "1"
    sys.argv = [sys.argv[0], *restantes]
    from contextlib import ExitStack
    with ExitStack() as recursos:
        recursos.enter_context(kalix_aplausos.recibir("mostrar"))
        recursos.enter_context(kalix_aplausos.recibir("apagar"))
        escena = None
        if animar_entrada:
            pid = os.getpid()
            lista = recursos.enter_context(kalix_aplausos.recibir(f"entrada-lista-{pid}"))
            entrega = f"entrada-entregada-{pid}"
            recursos.enter_context(kalix_aplausos.recibir(entrega))
            try:
                proceso = kalix_aplausos.lanzar("--escena-entrada-aplausos", str(pid))
            except OSError:
                pass
            else:
                escena = (proceso, lista, entrega)
                recursos.callback(kalix_aplausos._comunicar, entrega, enviar=True)
        from kalix_window import main as arrancar_ventana
        return arrancar_ventana(mostrar=opciones.mostrar or animar_entrada,
                                animar_entrada=animar_entrada, escena_inicial=escena)


if __name__ == "__main__":
    sys.exit(main())
