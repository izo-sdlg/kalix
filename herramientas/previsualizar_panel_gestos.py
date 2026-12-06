"""Capturas de los tres paneles, con manos ilustrativas y sin abrir la cámara."""
import os
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))


def main():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    import cv2
    import numpy as np
    from PyQt6.QtWidgets import QApplication
    from PyQt6.QtGui import QFontDatabase
    from gestos_menu import MenuDeGestos
    from gestos_engine import Mano
    from gestos_vista import preparar_vista
    app = QApplication.instance() or QApplication([])
    # El panel real comparte la aplicación con qdarktheme. Las capturas
    # deben probar esa herencia, no solo un QWidget en una aplicación vacía.
    import qdarktheme
    qdarktheme.setup_theme("dark")
    for nombre in ("segoeui.ttf", "seguisb.ttf", "seguiemj.ttf"):
        QFontDatabase.addApplicationFont(f"C:/Windows/Fonts/{nombre}")
    marco = np.zeros((480, 640, 3), np.uint8)
    marco[:] = (27, 32, 36)
    for x in range(0, 640, 40):
        cv2.line(marco, (x, 0), (x, 480), (38, 43, 47), 1)
    for y in range(0, 480, 40):
        cv2.line(marco, (0, y), (640, y), (38, 43, 47), 1)
    puntos = [(0, .8), (-.07, .7), (-.12, .6), (-.16, .53), (-.2, .49),
              (-.06, .55), (-.06, .41), (-.06, .3), (-.06, .21),
              (0, .53), (0, .36), (0, .24), (0, .15),
              (.06, .56), (.06, .4), (.06, .29), (.06, .21),
              (.12, .62), (.13, .5), (.14, .41), (.15, .34)]
    manos = [Mano([(x + .28, y) for x, y in puntos], "Open_Palm", .93),
             Mano([(x + .73, y) for x, y in puntos], "Pointing_Up", .88)]
    vista = preparar_vista(marco, manos, {"llave": 0, "actor": 1, "habilitado": True,
                                        "puntero_centro": (.67, .21)}, [])
    w = MenuDeGestos()
    w.set_freno("ctrl+shift+q")
    destino = RAIZ / "kalix_backups" / "disenos_gestos_2026-10-18"
    destino.mkdir(parents=True, exist_ok=True)
    for n, clave in enumerate(("estudio", "claro", "lateral")):
        w.diseno.setCurrentIndex(n)
        w.set_estado("armado")
        w.mostrar()
        app.processEvents()
        w.set_vista(vista)
        w.ultima_accion.setText("Demostración de diseño · cámara simulada")
        app.processEvents()
        w.grab().save(str(destino / f"{clave}.png"))
    w.close()
    print(destino)


if __name__ == "__main__":
    main()
