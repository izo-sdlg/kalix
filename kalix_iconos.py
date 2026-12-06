"""
Iconos de KALIX, dibujados a mano con QPainter.

Nada de glifos de fuente: Windows sirve varios símbolos (◈, ⇩...) desde la
fuente de emoji, que los pinta a color y se salta la paleta. Dibujándolos
aquí siempre obedecen el color que se les pase y se ven igual de nítidos
en cualquier equipo.
"""

from PyQt6.QtCore import Qt, QPointF, QRectF, QSize
from PyQt6.QtGui import QPainter, QPen, QColor, QPolygonF
from PyQt6.QtWidgets import QPushButton


class BotonIcono(QPushButton):
    """Botón cuadrado con un icono vectorial. El fondo lo pone la hoja de estilos."""

    def __init__(self, nombre, tooltip="", color="#e8e6f0", lado=32, parent=None):
        super().__init__(parent)
        self.nombre = nombre
        self._color = QColor(color)
        self.setFixedSize(lado, lado)
        self.setToolTip(tooltip)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFlat(True)

    def set_color(self, color):
        self._color = QColor(color)
        self.update()

    def sizeHint(self):
        return QSize(self.width(), self.height())

    def paintEvent(self, evento):
        super().paintEvent(evento)  # fondo, borde y estado (hover) del estilo

        pintor = QPainter(self)
        pintor.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        pintor.translate(self.width() / 2.0, self.height() / 2.0)

        lado = min(self.width(), self.height())
        u = lado / 32.0   # los iconos se dibujan pensados para 32 px
        lapiz = QPen(self._color, max(1.2, 1.5 * u))
        lapiz.setCapStyle(Qt.PenCapStyle.RoundCap)
        lapiz.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        pintor.setPen(lapiz)
        pintor.setBrush(Qt.BrushStyle.NoBrush)

        dibujar = getattr(self, f"_dibujar_{self.nombre}", None)
        if dibujar is not None:
            dibujar(pintor, u)
        pintor.end()

    # ---------- repertorio ----------
    def _dibujar_confirmar(self, pintor, u):
        pintor.drawRoundedRect(QRectF(-8*u, -7*u, 16*u, 14*u), 3*u, 3*u)
        pintor.drawPolyline(QPolygonF([QPointF(-4*u, 0), QPointF(-u, 3*u), QPointF(5*u, -3*u)]))

    def _dibujar_correo(self, pintor, u):
        pintor.drawRoundedRect(QRectF(-8*u, -5.5*u, 16*u, 11*u), 1.5*u, 1.5*u)
        pintor.drawPolyline(QPolygonF([QPointF(-7*u, -4*u), QPointF(0, u), QPointF(7*u, -4*u)]))

    def _dibujar_portapapeles(self, pintor, u):
        pintor.drawRoundedRect(QRectF(-6*u, -6*u, 12*u, 14*u), 2*u, 2*u)
        pintor.setBrush(self._color)
        pintor.drawRoundedRect(QRectF(-3*u, -8*u, 6*u, 3*u), u, u)

    def _dibujar_bitacora(self, pintor, u):
        """Hojas apiladas: el historial."""
        pintor.drawRoundedRect(QRectF(-6 * u, -7 * u, 12 * u, 14 * u), 2 * u, 2 * u)
        for i in (-3, 0, 3):
            pintor.drawLine(QPointF(-3.5 * u, i * u), QPointF(3.5 * u, i * u))

    def _dibujar_hud(self, pintor, u):
        """Rombo: el HUD flotante de macros."""
        rombo = QPolygonF([
            QPointF(0, -7 * u), QPointF(7 * u, 0),
            QPointF(0, 7 * u), QPointF(-7 * u, 0),
        ])
        pintor.setBrush(self._color)
        pintor.drawPolygon(rombo)

    def _dibujar_tema(self, pintor, u):
        """Círculo mitad lleno: apariencia."""
        radio = 7 * u
        pintor.drawEllipse(QPointF(0, 0), radio, radio)
        pintor.setBrush(self._color)
        pintor.setPen(Qt.PenStyle.NoPen)
        camino = QRectF(-radio, -radio, radio * 2, radio * 2)
        pintor.drawPie(camino, -90 * 16, 180 * 16)

    def _dibujar_descargas(self, pintor, u):
        """Flecha a la bandeja: carpeta de descargas."""
        pintor.drawLine(QPointF(0, -7 * u), QPointF(0, 2 * u))
        pintor.drawLine(QPointF(-3.5 * u, -1.5 * u), QPointF(0, 2 * u))
        pintor.drawLine(QPointF(3.5 * u, -1.5 * u), QPointF(0, 2 * u))
        pintor.drawLine(QPointF(-6 * u, 6 * u), QPointF(6 * u, 6 * u))

    def _dibujar_microfono(self, pintor, u):
        """Cápsula con base: el micrófono."""
        pintor.setBrush(self._color)
        pintor.setPen(Qt.PenStyle.NoPen)
        pintor.drawRoundedRect(QRectF(-2.6 * u, -8 * u, 5.2 * u, 10 * u), 2.6 * u, 2.6 * u)
        pintor.setBrush(Qt.BrushStyle.NoBrush)
        lapiz = QPen(self._color, max(1.2, 1.5 * u))
        lapiz.setCapStyle(Qt.PenCapStyle.RoundCap)
        pintor.setPen(lapiz)
        pintor.drawArc(QRectF(-5.5 * u, -5 * u, 11 * u, 10 * u), 180 * 16, 180 * 16)
        pintor.drawLine(QPointF(0, 5 * u), QPointF(0, 8 * u))

    def _dibujar_silencio(self, pintor, u):
        """El micrófono, tachado."""
        self._dibujar_microfono(pintor, u)
        pintor.drawLine(QPointF(-7 * u, -7 * u), QPointF(7 * u, 7 * u))

    def _dibujar_enviar(self, pintor, u):
        """Punta de flecha: mandar el comando."""
        pintor.setBrush(self._color)
        pintor.setPen(Qt.PenStyle.NoPen)
        pintor.drawPolygon(QPolygonF([
            QPointF(-4 * u, -6 * u), QPointF(6 * u, 0), QPointF(-4 * u, 6 * u),
        ]))

    def _dibujar_cerrar(self, pintor, u):
        pintor.drawLine(QPointF(-4.5 * u, -4.5 * u), QPointF(4.5 * u, 4.5 * u))
        pintor.drawLine(QPointF(4.5 * u, -4.5 * u), QPointF(-4.5 * u, 4.5 * u))

    def _dibujar_captura(self, pintor, u):
        """Recuadro con visor: captura de pantalla."""
        pintor.drawRoundedRect(QRectF(-7 * u, -5 * u, 14 * u, 10 * u), 2 * u, 2 * u)
        pintor.drawEllipse(QPointF(0, 0), 2.5 * u, 2.5 * u)

    def _dibujar_estudio(self, pintor, u):
        """Birrete: modo estudiante."""
        pintor.setBrush(self._color)
        pintor.setPen(Qt.PenStyle.NoPen)
        pintor.drawPolygon(QPolygonF([
            QPointF(0, -6 * u), QPointF(8 * u, -2 * u),
            QPointF(0, 2 * u), QPointF(-8 * u, -2 * u),
        ]))
        pintor.setBrush(Qt.BrushStyle.NoBrush)
        lapiz = QPen(self._color, max(1.2, 1.4 * u))
        pintor.setPen(lapiz)
        pintor.drawLine(QPointF(4 * u, -0.2 * u), QPointF(4 * u, 5 * u))

    def _dibujar_consola(self, pintor, u):
        """Ventana con cursor: mostrar/ocultar la consola."""
        pintor.drawRoundedRect(QRectF(-7 * u, -6 * u, 14 * u, 12 * u), 2 * u, 2 * u)
        pintor.drawLine(QPointF(-4 * u, -1 * u), QPointF(-1.5 * u, 1 * u))
        pintor.drawLine(QPointF(-4 * u, 3 * u), QPointF(-1.5 * u, 1 * u))
        pintor.drawLine(QPointF(0.5 * u, 3 * u), QPointF(4 * u, 3 * u))

    def _dibujar_rec(self, pintor, u):
        """Punto de grabación."""
        pintor.setBrush(self._color)
        pintor.setPen(Qt.PenStyle.NoPen)
        pintor.drawEllipse(QPointF(0, 0), 5.5 * u, 5.5 * u)

    def _dibujar_trabajo(self, pintor, u):
        """Maletín: modo trabajo."""
        pintor.drawRoundedRect(QRectF(-7 * u, -3 * u, 14 * u, 9 * u), 1.5 * u, 1.5 * u)
        pintor.drawLine(QPointF(-3 * u, -3 * u), QPointF(-3 * u, -6 * u))
        pintor.drawLine(QPointF(-3 * u, -6 * u), QPointF(3 * u, -6 * u))
        pintor.drawLine(QPointF(3 * u, -6 * u), QPointF(3 * u, -3 * u))

    def _dibujar_leer(self, pintor, u):
        """Ojo: leer la pantalla."""
        pintor.drawArc(QRectF(-8 * u, -6 * u, 16 * u, 12 * u), 0, 180 * 16)
        pintor.drawArc(QRectF(-8 * u, -6 * u, 16 * u, 12 * u), 180 * 16, 180 * 16)
        pintor.setBrush(self._color)
        pintor.setPen(Qt.PenStyle.NoPen)
        pintor.drawEllipse(QPointF(0, 0), 2.2 * u, 2.2 * u)
