"""Fundidos de widgets Qt en píxeles lógicos, sin reescalar el texto."""
from PyQt6.QtCore import QEasingCurve, QPointF, QRect, QRectF, QSize, Qt, QVariantAnimation
from PyQt6.QtGui import QColor, QImage, QPainter, QPixmap
from PyQt6.QtWidgets import QStackedWidget, QWidget


class CambioDeVista(QWidget):
    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.anterior = QPixmap()
        self.siguiente = QPixmap()
        self.fraccion = 0.
        self.marco = None
        self.contorno = None
        self.sobre_contenido = False
        self.direccion = 0
        self._mezcla = QImage()
        self.hide()

    def preparar(self, anterior, siguiente, rect, *, sobre_contenido=False, direccion=0):
        self.anterior, self.siguiente = anterior, siguiente
        self.fraccion = 0.
        self.marco = None
        self.contorno = None
        self.sobre_contenido = sobre_contenido
        self.direccion = direccion
        self.setGeometry(rect)
        self.show()
        self.raise_()
        self.update()

    def limpiar(self):
        self.hide()
        self.anterior = QPixmap()
        self.siguiente = QPixmap()
        self.sobre_contenido = False
        self.direccion = 0
        self._mezcla = QImage()

    def actualizar(self, avance, marco=None, contorno=None):
        self.fraccion = avance
        self.marco = marco
        self.contorno = contorno
        self.update()

    def paintEvent(self, event):
        pintor = QPainter(self)
        if self.contorno is not None:
            pintor.setRenderHint(QPainter.RenderHint.Antialiasing)
            pintor.setClipPath(self.contorno)
        marco = self.marco if self.marco is not None else self.rect()
        pintor.setClipRect(marco, Qt.ClipOperation.IntersectClip)
        if self.sobre_contenido:
            # Los controles ya están activos. Mantén breve la superposición
            # con el fotograma anterior cuando el layout cambia de tamaño.
            fin = .73 if self.marco is not None else .93
            entrada = self._suavizar(self.fraccion, .1, fin)
            self._dibujar(pintor, self.anterior, 1. - entrada, marco)
            return
        if self.siguiente.isNull():
            salida = max(0., 1. - 1.9 * self.fraccion)
            self._dibujar(pintor, self.anterior, salida, marco)
            return
        if self.direccion:
            self._pintar_desplazamiento(pintor, marco)
        else:
            self._pintar_mezcla(pintor, marco, self._suavizar(self.fraccion, .23, .77))

    def _pintar_desplazamiento(self, pintor, marco):
        # La cabecera conserva su altura. El contenido pasa por debajo como
        # dos páginas contiguas, sin dibujar dos juegos de texto uno sobre otro.
        cabecera = min(38, marco.height()) if self.marco is not None else 0
        if cabecera:
            pintor.save()
            pintor.setClipRect(QRect(marco.x(), marco.y(), marco.width(), cabecera),
                               Qt.ClipOperation.IntersectClip)
            mezcla = self._suavizar(self.fraccion, .15, .85)
            self._pintar_mezcla(pintor, marco, mezcla, hasta=marco.y() + cabecera)
            pintor.restore()
            pintor.setClipRect(marco.adjusted(0, cabecera, 0, 0), Qt.ClipOperation.IntersectClip)
        else:
            pintor.fillRect(marco, QColor("#08080a"))
        if self.direccion > 0:
            recorrido = max(0, round(self.anterior.deviceIndependentSize().height()) - cabecera)
            sale = -round(recorrido * self.fraccion)
            entra = sale + recorrido
        else:
            recorrido = max(0, round(self.siguiente.deviceIndependentSize().height()) - cabecera)
            sale = round(recorrido * self.fraccion)
            entra = sale - recorrido
        self._dibujar(pintor, self.anterior, 1., marco, desplazamiento=sale, desde=cabecera)
        self._dibujar(pintor, self.siguiente, 1., marco, desplazamiento=entra, desde=cabecera)

    def _pintar_mezcla(self, pintor, marco, avance, *, hasta=None):
        if avance <= 0.:
            self._dibujar(pintor, self.anterior, 1., marco)
        elif avance >= 1.:
            self._dibujar(pintor, self.siguiente, 1., marco)
        else:
            # Composición premultiplicada para que el negro de fondo no apague
            # dos veces el contenido cuando se mezclan las superficies.
            escala = self.devicePixelRatioF()
            tamano = QSize(self.width(), hasta if hasta is not None else self.height()) * escala
            if self._mezcla.size() != tamano or self._mezcla.devicePixelRatio() != escala:
                self._mezcla = QImage(tamano, QImage.Format.Format_ARGB32_Premultiplied)
                self._mezcla.setDevicePixelRatio(escala)
            self._mezcla.fill(Qt.GlobalColor.transparent)
            mezcla = QPainter(self._mezcla)
            mezcla.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
            self._dibujar(mezcla, self.anterior, 1. - avance, marco)
            self._dibujar(mezcla, self.siguiente, avance, marco)
            mezcla.end()
            pintor.drawImage(0, 0, self._mezcla)

    @staticmethod
    def _suavizar(fraccion, inicio, fin):
        t = max(0., min(1., (fraccion - inicio) / (fin - inicio)))
        return t * t * (3 - 2 * t)

    @staticmethod
    def _dibujar(pintor, imagen, opacidad, marco, *, desplazamiento=0, desde=0):
        if imagen.isNull() or opacidad <= 0.:
            return
        tamano = imagen.deviceIndependentSize()
        x = marco.x() + round((marco.width() - tamano.width()) / 2)
        y = marco.y() + desplazamiento
        pintor.save()
        if desde:
            pintor.setClipRect(QRectF(x, y + desde, tamano.width(), tamano.height() - desde),
                               Qt.ClipOperation.IntersectClip)
        pintor.setOpacity(opacidad)
        pintor.drawPixmap(QPointF(x, y), imagen)
        pintor.restore()


class PilaAnimada(QStackedWidget):
    """Mantiene visibles la cabecera y los controles ajenos a la página."""
    def __init__(self, parent=None, *, desplazar=False):
        super().__init__(parent)
        self.desplazar = desplazar
        # Fuera del layout para conservar los índices y el foco de las páginas.
        self.cambio = CambioDeVista(self)
        self.fundido = QVariantAnimation(self)
        self.fundido.setStartValue(0.)
        self.fundido.setEndValue(1.)
        self.fundido.setDuration(225 if desplazar else 190)
        self.fundido.setEasingCurve(QEasingCurve.Type.InOutSine)
        self.fundido.valueChanged.connect(self._dibujar)
        self.fundido.finished.connect(self.cambio.limpiar)

    def setCurrentIndex(self, indice):
        if (not 0 <= indice < self.count() or indice == self.currentIndex() or not self.isVisible()
                or not getattr(self.window(), "motion", True)):
            super().setCurrentIndex(indice)
            return
        # Captura también el fundido en curso cuando se encadenan varios clics.
        anterior = self.grab()
        self.terminar_fundido()
        direccion = 1 if indice > self.currentIndex() else -1
        super().setCurrentIndex(indice)
        if self.desplazar:
            self.cambio.preparar(anterior, self.grab(), self.rect(), direccion=direccion)
        else:
            self.cambio.preparar(anterior, QPixmap(), self.rect(), sobre_contenido=True)
        self.fundido.start()

    def setCurrentWidget(self, widget):
        self.setCurrentIndex(self.indexOf(widget))

    def _dibujar(self, avance):
        self.cambio.actualizar(avance)

    def terminar_fundido(self):
        self.fundido.stop()
        self.cambio.limpiar()

    def hideEvent(self, event):
        self.terminar_fundido()
        super().hideEvent(event)

    def resizeEvent(self, event):
        self.cambio.setGeometry(self.rect())
        super().resizeEvent(event)
