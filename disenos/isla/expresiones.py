"""Reacciones de los ojos de la muesca, independientes del estado del núcleo."""
import math
import sys

from PyQt6.QtCore import QVariantAnimation


SEGUNDOS_SIESTA = 60


def inactividad_sesion():
    """Segundos desde la última entrada en la sesión de Windows."""
    if sys.platform != "win32":
        return None
    try:
        import pywintypes
        import win32api
    except ImportError:
        return None
    try:
        ultima = win32api.GetLastInputInfo()
        # Ambos contadores DWORD vuelven a cero cada 49,7 días.
        return ((win32api.GetTickCount() - ultima) & 0xffffffff) / 1000
    except (pywintypes.error, OSError):
        return None


class ReaccionOjos(QVariantAnimation):
    DURACION = {
        "siesta": 680,
        "regreso": 920,
        "toque": 420,
        "mareo": 1150,
        "guiño": 520,
    }

    def __init__(self, superficie):
        super().__init__(superficie)
        self.nombre = ""
        self.lado = 1
        self.setStartValue(0.)
        self.setEndValue(1.)
        self.valueChanged.connect(lambda _: superficie.update())
        self.finished.connect(self._terminar)

    def mostrar(self, nombre, lado=1):
        clave = nombre.lower()
        if clave not in self.DURACION:
            return
        self.stop()
        self.nombre = clave
        self.lado = lado
        self.setDuration(self.DURACION[clave])
        self.start()
        self.parent().update()

    def limpiar(self):
        if self.nombre:
            self.stop()
            self.nombre = ""
            self.parent().update()

    def _terminar(self):
        if self.nombre != "siesta":
            self.limpiar()

    def progreso(self):
        val = self.currentValue()
        return float(val) if val is not None else 0.0

    def transformar(self, pintor):
        """Transformación relativa al centro de los ojos, en píxeles lógicos."""
        t = self.progreso()
        if self.nombre == "siesta":
            caida = t * t * (3 - 2 * t)
            pintor.translate(0, 2.2 * caida)
            if t < 0.72:
                pintor.scale(1 + .16 * caida, 1 - .74 * caida)
        elif self.nombre == "regreso":
            apertura = min(1., t * 3.8)
            salto = math.sin(math.pi * t) ** 2
            pintor.translate(0, 2.2 * (1 - apertura) - 2.6 * salto)
            pintor.scale(1 + .16 * (1 - apertura) + .06 * salto, .24 + .76 * apertura + .28 * salto)
        elif self.nombre == "toque":
            rebote = (1 - t) ** 2 * math.cos(2 * math.pi * t)
            pintor.translate(4.2 * self.lado * rebote, 1.4 * rebote)
            pintor.rotate(10 * self.lado * rebote)
            pintor.scale(1 + .15 * rebote, 1 - .48 * rebote)
        elif self.nombre == "mareo":
            vaiven = math.sin(4 * math.pi * t) * (1 - t * 0.45)
            pintor.translate(2.6 * vaiven, -0.8 * abs(vaiven))
            pintor.rotate(8 * vaiven)
        elif self.nombre == "guiño":
            impulso = math.sin(math.pi * t)
            pintor.translate(0.9 * self.lado * impulso, -0.7 * impulso)
            pintor.rotate(-4.5 * self.lado * impulso)
