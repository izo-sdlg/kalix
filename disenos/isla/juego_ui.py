"""Modo juego y selección de ejecutables para juegos en ventana."""
import ntpath

from PyQt6.QtWidgets import QComboBox, QFileDialog, QHBoxLayout, QVBoxLayout, QWidget

from .isla import Choice, button, label


def selector_modo(actual):
    selector = Choice()
    selector.setAccessibleName("Modo juego")
    for nombre, valor in (("Automático", "auto"), ("Siempre activo", "manual"), ("Desactivado", "off")):
        selector.addItem(nombre, valor)
    selector.setCurrentIndex(selector.findData(actual))
    return selector


class AjusteModoJuego(QWidget):
    def __init__(self, isla):
        super().__init__()
        self.setStyleSheet("background: transparent;")
        caja = QVBoxLayout(self)
        caja.setContentsMargins(0, 4, 0, 0)
        caja.setSpacing(8)
        self.modo = selector_modo(isla.modo_juego)
        caja.addWidget(self.modo)
        self.ayuda = label("Añade el ejecutable de un juego para detectarlo también en ventana.", "muted")
        self.ayuda.setWordWrap(True)
        caja.addWidget(self.ayuda)
        fila = QHBoxLayout()
        fila.setSpacing(6)
        self.lista = Choice()
        self.lista.setAccessibleName("Ejecutables de juegos")
        self.lista.setPlaceholderText("Sin juegos añadidos")
        self.lista.setMinimumContentsLength(10)
        self.lista.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.anadir = button("Añadir…", self.elegir)
        self.quitar = button("Quitar", lambda: self.lista.removeItem(self.lista.currentIndex()))
        self.quitar.setProperty("peligro", True)
        fila.addWidget(self.lista, 1)
        fila.addWidget(self.anadir)
        fila.addWidget(self.quitar)
        caja.addLayout(fila)
        self.lista.currentIndexChanged.connect(self.reflejar)
        self.modo.currentIndexChanged.connect(self.reflejar)
        self.agregar(isla.juegos_elegidos)
        self.reflejar()

    def reflejar(self):
        disponible = self.modo.currentData() == "auto"
        self.lista.setToolTip(self.lista.currentData() or "")
        self.lista.setEnabled(disponible and bool(self.lista.count()))
        self.anadir.setEnabled(disponible)
        self.quitar.setEnabled(disponible and self.lista.currentIndex() >= 0)

    def elegir(self):
        rutas, _ = QFileDialog.getOpenFileNames(self, "Elegir juegos", "", "Ejecutables de Windows (*.exe)")
        self.agregar(rutas)

    def agregar(self, rutas):
        existentes = {ntpath.normcase(ruta) for ruta in self.rutas()}
        for ruta in rutas:
            clave = ntpath.normcase(ruta)
            if clave not in existentes:
                self.lista.addItem(ntpath.basename(ruta), ruta)
                self.lista.setCurrentIndex(self.lista.count() - 1)
                existentes.add(clave)

    def rutas(self):
        return [self.lista.itemData(i) for i in range(self.lista.count())]
