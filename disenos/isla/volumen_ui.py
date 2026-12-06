"""Control visual del volumen del sistema en estética Obsidiana / TwoCode."""
from PyQt6.QtCore import QRectF, QSize, Qt, QSignalBlocker
from PyQt6.QtGui import QColor, QPainter, QPainterPath
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QSlider, QVBoxLayout

from kalix_volumen import SalidaWindows
from .tema import icono_vector, pintar_tarjeta_luz


class PanelVolumen(QFrame):
    def __init__(self, tarjeta):
        super().__init__()
        self.tarjeta = tarjeta
        self.salida = SalidaWindows()
        self.identificador = None
        self.aviso = ""
        self._silenciado = False

        caja = QVBoxLayout(self)
        caja.setContentsMargins(15, 11, 15, 11)
        caja.setSpacing(8)

        fila = QHBoxLayout()
        fila.setSpacing(8)
        titulo = QLabel("Volumen de salida")
        titulo.setStyleSheet("font-weight:600; font-size:15px; color:#f5f5f7;")
        fila.addWidget(titulo, 1)
        self.porcentaje = QLabel("—")
        self.porcentaje.setStyleSheet("font: 700 20px 'Consolas', monospace; color:#ffffff;")
        fila.addWidget(self.porcentaje)
        caja.addLayout(fila)

        self.dispositivo = QLabel()
        self.dispositivo.setTextFormat(Qt.TextFormat.PlainText)
        self.dispositivo.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.dispositivo.setStyleSheet("color:#b5b5c2; font-size:12px;")
        caja.addWidget(self.dispositivo)

        controles = QHBoxLayout()
        controles.setSpacing(10)
        self.nivel = QSlider(Qt.Orientation.Horizontal)
        self.nivel.setAccessibleName("Volumen de salida de Windows")
        self.nivel.setRange(0, 100)
        self.nivel.setTracking(False)
        self.nivel.setCursor(Qt.CursorShape.PointingHandCursor)
        self.nivel.setStyleSheet("""
            QSlider { background: transparent; }
            QSlider::groove:horizontal {
                height: 8px; border-radius: 4px; background: rgba(255, 255, 255, 0.14);
            }
            QSlider::sub-page:horizontal {
                height: 8px; border-radius: 4px; background: #f5f5f7;
            }
            QSlider::add-page:horizontal {
                height: 8px; border-radius: 4px; background: rgba(255, 255, 255, 0.14);
            }
            QSlider::handle:horizontal {
                width: 16px; height: 16px; margin: -4px 0; border-radius: 8px;
                background: #ffffff; border: 1px solid rgba(0, 0, 0, 0.25);
            }
        """)
        self.nivel.sliderMoved.connect(lambda n: self.porcentaje.setText(f"{n} %"))
        self.nivel.valueChanged.connect(self.cambiar)
        self.silencio = QPushButton("Silenciar")
        self.silencio.setCursor(Qt.CursorShape.PointingHandCursor)
        self.silencio.setIconSize(QSize(15, 15))
        self.silencio.clicked.connect(lambda: self.cambiar())
        controles.addWidget(self.nivel, 1)
        controles.addWidget(self.silencio)
        caja.addLayout(controles)
        self._sin_salida()

    def _reflejar_icono(self, silenciado):
        self._silenciado = bool(silenciado)
        nombre = "silencio" if self._silenciado else "volumen"
        color = "#f3a4aa" if self._silenciado else "#f5f5f7"
        self.silencio.setIcon(icono_vector(nombre, color, tam=15))
        self.silencio.setProperty("peligro", self._silenciado)
        self.silencio.style().unpolish(self.silencio)
        self.silencio.style().polish(self.silencio)
        self.update()

    def _sin_salida(self):
        self.identificador = None
        self.nivel.setEnabled(False)
        self.silencio.setEnabled(False)
        self.silencio.setText("Silenciar")
        self._reflejar_icono(False)
        self.porcentaje.setText("—")
        self.dispositivo.setText("Salida de audio no disponible")
        self.dispositivo.setToolTip("")
        with QSignalBlocker(self.nivel):
            self.nivel.setValue(0)
        self.tarjeta.content("Sin salida", "Audio de Windows", "#c99672", "#3c2e28")

    def actualizar(self):
        if self.nivel.isSliderDown():
            return
        try:
            identificador, nombre, nivel, silencio = self.salida.leer()
        except Exception:
            self.salida.dispositivo = None
            self._sin_salida()
            return
        self.identificador = identificador
        self.nivel.setEnabled(True)
        self.silencio.setEnabled(True)
        self.silencio.setText("Activar sonido" if silencio else "Silenciar")
        self._reflejar_icono(silencio)
        self.porcentaje.setText(f"{nivel} %")
        self.dispositivo.setText(self.aviso or nombre)
        self.dispositivo.setToolTip(nombre)
        with QSignalBlocker(self.nivel):
            self.nivel.setValue(nivel)
        self.tarjeta.content("Silenciado" if silencio else f"{nivel} %", nombre, "#c99672", "#3c2e28")

    def cambiar(self, porcentaje=None):
        if self.identificador is None:
            return
        try:
            aplicado = self.salida.cambiar(self.identificador, porcentaje)
            self.aviso = "" if aplicado else "Cambió la salida. Vuelve a ajustar el volumen."
        except Exception:
            self.aviso = "Windows no pudo aplicar el cambio."
            self.salida.dispositivo = None
        self.actualizar()

    def showEvent(self, event):
        super().showEvent(event)
        self.aviso = ""
        self.actualizar()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        box = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        shape = QPainterPath()
        shape.addRoundedRect(box, 16, 16)
        p.setClipPath(shape)
        tinte = "#e06c75" if self._silenciado else "#c99672"
        pintar_tarjeta_luz(p, shape, box, tinte, intensidad=0.82)
        p.setClipping(False)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QColor(255, 255, 255, 28))
        p.drawPath(shape)
