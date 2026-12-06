"""Vista nativa de Materia sin iniciar voz, cámara, hotkeys ni red.

Sin argumentos produce capturas. Con --interactiva permite probar las ventanas
y la mascota sobre el escritorio. Usa configuración y bases temporales propias.
"""
import argparse
from contextlib import ExitStack
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--interactiva", action="store_true")
    parser.add_argument("--verificar-escritorio", action="store_true")
    parser.add_argument("--salida", type=Path, default=RAIZ / "disenos" / "kalix-futuros" / "implementacion")
    args = parser.parse_args()
    if not args.interactiva and not args.verificar_escritorio:
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
    import kalix_paths
    from PyQt6 import sip
    from PyQt6.QtCore import QTimer
    from PyQt6.QtGui import QFont, QFontDatabase
    from PyQt6.QtWidgets import QApplication

    carpeta_temporal = RAIZ / ".kalix-preview"
    carpeta_temporal.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="materia-", dir=carpeta_temporal) as temporal, ExitStack() as pila:
        ruta_temporal = Path(temporal).resolve()
        if ruta_temporal.parent != carpeta_temporal.resolve():
            raise RuntimeError("La carpeta temporal debe pertenecer al espacio de pruebas.")
        pila.enter_context(patch.object(kalix_paths, "data_root", lambda: ruta_temporal))
        import kalix_window
        from kalix_database import KalixDatabase
        def nucleo_de_vista(self):
            self.neural = SimpleNamespace(
                modo_silencio=True, gestos_activos=False,
                estudiante=SimpleNamespace(activo=False),
                voice=SimpleNamespace(is_speaking=False, speech_id=0, last_speech_text="", palabras=[]),
                procesar_comando_manual=lambda texto: self.terminal_text.append("Vista previa: " + texto))
            self.lector_nivel = None
            self._refrescar_chips()
        def salir(self):
            self.espacio.cerrar()
            self.mascota.hide()
            self.overlay.hide()
            QApplication.instance().quit()
        for nombre in ("_start_heartbeat", "_start_network_scanner", "_start_scheduler",
                       "_arrancar_atajo_de_emergencia", "_arrancar_lector_nivel"):
            pila.enter_context(patch.object(kalix_window.KalixWindow, nombre, lambda self: None))
        pila.enter_context(patch.object(kalix_window.KalixWindow, "_start_neural_engine", nucleo_de_vista))
        pila.enter_context(patch.object(kalix_window.KalixWindow, "check_autostart", lambda self: False))
        pila.enter_context(patch.object(kalix_window.KalixWindow, "close_application", salir))
        pila.enter_context(patch.object(kalix_window, "MacroEngine", lambda: SimpleNamespace(
            grabando=False, db=KalixDatabase())))
        app = QApplication(sys.argv[:1])
        app.setQuitOnLastWindowClosed(False)
        for fuente in ("segoeui.ttf", "seguisb.ttf", "georgia.ttf"):
            ruta = Path("C:/Windows/Fonts") / fuente
            if ruta.exists():
                QFontDatabase.addApplicationFont(str(ruta))
        app.setFont(QFont("Segoe UI", 10))
        ventana = kalix_window.KalixWindow()
        ventana.setWindowTitle("Kalix · Vista previa nativa · Sin voz ni cámara")
        ventana.resize(1240, 820)
        ventana.overlay.hide()
        for aviso in ventana._widgets_activos.values():
            aviso.hide()
        ventana._set_estado_visual("reposo")
        ventana.command_input.setPlaceholderText("Vista previa · abre Kalix normalmente para usar el asistente")
        ventana.show()
        app.processEvents()
        if args.verificar_escritorio:
            import ctypes
            from ctypes import wintypes
            import json
            from PyQt6.QtTest import QTest
            visible = ctypes.windll.user32.IsWindowVisible
            visible.argtypes = [wintypes.HWND]
            visible.restype = wintypes.BOOL
            estilo = ctypes.windll.user32.GetWindowLongPtrW
            estilo.argtypes = [wintypes.HWND, ctypes.c_int]
            estilo.restype = ctypes.c_ssize_t
            QTest.qWait(250)
            hwnd = int(ventana.mascota.winId())
            flags = estilo(hwnd, -20)
            comprobaciones = {"ventana_nativa": bool(visible(hwnd)),
                               "sobre_otras_ventanas": bool(flags & 0x8),
                               "sin_boton_en_barra_de_tareas": bool(flags & 0x80)}
            ventana.hide()
            QTest.qWait(100)
            comprobaciones["visible_con_principal_oculta"] = bool(visible(hwnd))
            ventana.showMinimized()
            QTest.qWait(100)
            comprobaciones["visible_con_principal_minimizada"] = bool(visible(hwnd))
            ventana.showNormal()
            ventana.close()
            QTest.qWait(100)
            comprobaciones["visible_al_cerrar_principal"] = bool(visible(hwnd))
            ventana.establecer_mascota_visible(False)
            QTest.qWait(100)
            comprobaciones["ocultar_desde_preferencia"] = not bool(visible(hwnd))
            ventana.establecer_mascota_visible(True)
            QTest.qWait(100)
            comprobaciones["volver_a_mostrar"] = bool(visible(hwnd))
            args.salida.mkdir(parents=True, exist_ok=True)
            (args.salida / "verificacion-escritorio.json").write_text(
                json.dumps(comprobaciones, ensure_ascii=False, indent=2), encoding="utf-8")
            print(json.dumps(comprobaciones, ensure_ascii=False))
            codigo = 0 if all(comprobaciones.values()) else 1
        elif args.interactiva:
            codigo = app.exec()
        else:
            args.salida.mkdir(parents=True, exist_ok=True)
            espacio = ventana.espacio
            espacio.contexto_texto.setPlainText("La energía pasa de los productores a los consumidores. "
                                               "La materia vuelve al medio a través de sus ciclos.")
            espacio.fuente.setText("Apunte de ejemplo · vista previa")
            for paleta in ("nacar", "glaciar"):
                ventana.elegir_paleta(paleta)
                for i, nombre in enumerate(("inicio", "contexto", "encargos", "momentos", "rutinas")):
                    espacio.ir(i)
                    app.processEvents()
                    ventana.grab().save(str(args.salida / f"{paleta}-{nombre}.png"))
                from kalix_settings import SettingsWindow
                preferencias = SettingsWindow(ventana)
                preferencias.resize(1040, 800)
                preferencias.show()
                for i, nombre in enumerate(("apariencia", "ia", "voz", "sistema", "rutas")):
                    preferencias._ir_a_seccion(i)
                    app.processEvents()
                    preferencias.grab().save(str(args.salida / f"{paleta}-preferencias-{nombre}.png"))
                preferencias.reject()
                sip.delete(preferencias)
                ventana.overlay.show()
                ventana.overlay.set_estado("escuchando")
                ventana.overlay._compacto = False
                ventana.overlay._herramientas_abiertas = False
                ventana.overlay._reflejar_disposicion()
                app.processEvents()
                ventana.overlay.grab().save(str(args.salida / f"{paleta}-hud.png"))
                ventana.overlay._herramientas_abiertas = True
                ventana.overlay._reflejar_disposicion()
                app.processEvents()
                ventana.overlay.grab().save(str(args.salida / f"{paleta}-hud-herramientas.png"))
                ventana.overlay._compacto = True
                ventana.overlay._reflejar_disposicion()
                app.processEvents()
                ventana.overlay.grab().save(str(args.salida / f"{paleta}-hud-compacto.png"))
                ventana.overlay.hide()
                espacio.ir(0)
                for mensaje in ("[SISTEMA] Tu espacio está listo.", "[USER]: Ayúdame a preparar mi exposición.",
                                 "[KALIX]: Podemos empezar con el guion y un ejemplo que puedas explicar.",
                                 "[ACCIÓN] Encargo guardado para retomar.", "[VOZ] Micrófono en pausa.",
                                 "[ERROR] El proveedor no respondió. Puedes reintentar la consulta."):
                    ventana.terminal_text.append(mensaje)
                ventana._cajon_abierto = True
                ventana.cajon.setGeometry(ventana._geometria_cajon(True))
                ventana.cajon.show()
                ventana.cajon.raise_()
                app.processEvents()
                ventana.grab().save(str(args.salida / f"{paleta}-bitacora.png"))
                ventana._cajon_abierto = False
                ventana.cajon.hide()
            espacio.flotar_contexto()
            app.processEvents()
            espacio.lente.grab().save(str(args.salida / "contexto-flotante.png"))
            espacio.lente.reject()
            ventana.elegir_paleta("nacar")
            ventana.mascota.grab().save(str(args.salida / "mimo-transparente.png"))
            mimo = ventana.mascota
            mimo.mostrar_opciones()
            app.processEvents()
            mimo.barra.grab().save(str(args.salida / "mimo-opciones.png"))
            mimo.ocultar_opciones()
            from PyQt6.QtTest import QTest
            from PIL import Image
            from PyQt6.QtGui import QImage
            cuadros = []
            mimo.saludar()
            for i in range(44):
                QTest.qWait(50)
                foto = mimo.grab().toImage().convertToFormat(QImage.Format.Format_RGBA8888)
                datos = foto.bits().asstring(foto.sizeInBytes())
                cuadros.append(Image.frombytes("RGBA", (foto.width(), foto.height()), datos,
                                               "raw", "RGBA", foto.bytesPerLine(), 1))
            cuadros[0].save(str(args.salida / "mimo-saludo.gif"), save_all=True,
                             append_images=cuadros[1:], duration=50, loop=0, disposal=2)
            codigo = 0
            print(f"Capturas nativas: {args.salida}")
        for timer in ventana.findChildren(QTimer):
            timer.stop()
        ventana.espacio.cerrar()
        sip.delete(ventana.mascota)
        sip.delete(ventana.overlay)
        sip.delete(ventana)
        return codigo


if __name__ == "__main__":
    raise SystemExit(main())
