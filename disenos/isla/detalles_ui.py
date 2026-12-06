"""Vistas de detalle dedicadas para Inicio y Sistema en estética Obsidiana / TwoCode."""
from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from .tema import dibujar_icono, pintar_tarjeta_luz


COLORES_DETALLE = {
    "Actividad": "#5eb6ff",
    "Enfoque": "#8e7ce6",
    "Equipo": "#68b5c4",
    "Modo juego": "#8e7ce6",
    "Volumen": "#c99672",
    "Bandeja": "#68a4df",
    "Copiados": "#9d94bb",
    "Archivos": "#5ec4a8",
}

ICONOS_DETALLE = {
    "Actividad": "isla",
    "Enfoque": "enfoque",
    "Equipo": "equipo",
    "Modo juego": "juego",
    "Volumen": "volumen",
    "Bandeja": "bandeja",
    "Copiados": "portapapeles",
    "Archivos": "archivos",
}


class InsigniaVisualDetalle(QWidget):
    """Muestra ojos vivos (Actividad), anillo de progreso (Enfoque) o icono vectorial."""

    def __init__(self, island, parent=None):
        super().__init__(parent)
        self.island = island
        self.clave = ""
        self.acento = QColor("#5eb6ff")
        self.fraccion = 1.0
        self.setFixedSize(56, 56)

    def configurar(self, clave, acento, fraccion=1.0):
        self.clave = clave
        self.acento = QColor(acento)
        self.fraccion = max(0.0, min(1.0, fraccion))
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        caja = QRectF(1, 1, self.width() - 2, self.height() - 2)
        p.setBrush(QColor("#0a0a0e"))
        p.setPen(QPen(QColor(self.acento.red(), self.acento.green(), self.acento.blue(), 80), 1.2))
        p.drawRoundedRect(caja, 16, 16)

        if self.clave == "Actividad":
            from .isla import eyes
            isla = self.island
            eyes(
                p, caja.center(), isla.estado_ojos(),
                blink=isla.motion and isla.blink,
                strength=isla.level,
                halo_color=self.acento,
            )
        elif self.clave == "Enfoque":
            anillo = caja.adjusted(10, 10, -10, -10)
            p.setPen(QPen(QColor(142, 124, 230, 55), 3.2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(anillo)
            p.setPen(QPen(QColor("#b6a5ff"), 3.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawArc(anillo, 90 * 16, -round(self.fraccion * 360 * 16))
            dibujar_icono(p, "enfoque", caja.adjusted(17, 17, -17, -17), "#e7e1ff", grosor=1.6)
        else:
            icono = ICONOS_DETALLE.get(self.clave, "espacio")
            dibujar_icono(p, icono, caja.adjusted(14, 14, -14, -14), self.acento.lighter(135), grosor=1.7)


class BarraMetrica(QWidget):
    """Medidor horizontal estilizado de CPU / Memoria para la vista Equipo."""

    def __init__(self, etiqueta, color, parent=None):
        super().__init__(parent)
        self.etiqueta = etiqueta
        self.color = QColor(color)
        self.porcentaje = 0
        self.texto_valor = "—"
        self.setFixedHeight(26)

    def actualizar(self, valor):
        try:
            num = int(round(float(valor)))
            self.porcentaje = max(0, min(100, num))
            self.texto_valor = f"{self.porcentaje} %"
        except (TypeError, ValueError):
            self.porcentaje = 0
            self.texto_valor = "—"
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = self.width()
        f = QFont("Segoe UI")
        f.setPixelSize(11)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor("#c4c4d0"))
        p.drawText(QRectF(0, 0, 88, 15), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, self.etiqueta)
        p.setPen(QColor("#f5f5f7"))
        f_num = QFont("Consolas")
        f_num.setPixelSize(11)
        f_num.setBold(True)
        p.setFont(f_num)
        p.drawText(QRectF(w - 52, 0, 52, 15), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                   self.texto_valor)
        pista = QRectF(0, 18, w, 6)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 26))
        p.drawRoundedRect(pista, 3, 3)
        if self.porcentaje > 0:
            relleno = QRectF(0, 18, max(6.0, w * self.porcentaje / 100.0), 6)
            p.setBrush(self.color)
            p.drawRoundedRect(relleno, 3, 3)


class PanelDetalleIsla(QFrame):
    """Tarjeta Obsidiana dedicada para Actividad, Enfoque, Equipo, Modo juego y vista previa."""

    def __init__(self, island):
        super().__init__(island)
        self.island = island
        self.clave = ""
        self.tinte = QColor("#5eb6ff")

        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(14, 11, 14, 11)
        raiz.setSpacing(8)

        # Fila superior: insignia visual + título + texto de detalle + presets/estado a la derecha
        top = QHBoxLayout()
        top.setSpacing(12)
        self.insignia = InsigniaVisualDetalle(island, self)
        top.addWidget(self.insignia, 0, Qt.AlignmentFlag.AlignVCenter)

        textos = QVBoxLayout()
        textos.setSpacing(2)
        fila_titulo = QHBoxLayout()
        fila_titulo.setSpacing(8)
        self.detail_title = QLabel("")
        self.detail_title.setTextFormat(Qt.TextFormat.PlainText)
        self.detail_title.setStyleSheet("font-size: 15px; font-weight: 600; color: #f5f5f7;")
        fila_titulo.addWidget(self.detail_title)
        self.insignia_estado = QLabel("")
        self.insignia_estado.setTextFormat(Qt.TextFormat.PlainText)
        self.insignia_estado.setFixedHeight(21)
        self.insignia_estado.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.insignia_estado.setStyleSheet(
            "font: 600 10px 'Consolas', monospace; padding: 0px 8px; border-radius: 8px; "
            "background: rgba(255,255,255,0.08); color: #d4d4de;"
        )
        self.insignia_estado.hide()
        fila_titulo.addWidget(self.insignia_estado, 0, Qt.AlignmentFlag.AlignVCenter)
        fila_titulo.addStretch()
        textos.addLayout(fila_titulo)

        self.detail_text = QLabel("")
        self.detail_text.setTextFormat(Qt.TextFormat.PlainText)
        self.detail_text.setWordWrap(True)
        self.detail_text.setStyleSheet("font-size: 12px; color: #b8b8c5;")
        textos.addWidget(self.detail_text)
        top.addLayout(textos, 1)
        raiz.addLayout(top)

        # Zona extra contextual (presets de Enfoque, barras de Equipo o píldoras de Modo juego)
        self.caja_presets = QWidget()
        self.caja_presets.setObjectName("CajaPresets")
        self.caja_presets.setStyleSheet("QWidget#CajaPresets { background: transparent; }")
        fila_presets = QHBoxLayout(self.caja_presets)
        fila_presets.setContentsMargins(0, 0, 0, 0)
        fila_presets.setSpacing(6)
        self.botones_enfoque = {}
        for mins in (15, 25, 45, 60):
            b = QPushButton(f"{mins} min")
            b.setProperty("segmento", True)
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _, m=mins: self.island.establecer_duracion_enfoque(m))
            fila_presets.addWidget(b)
            self.botones_enfoque[mins] = b
        fila_presets.addStretch()
        self.caja_presets.hide()
        raiz.addWidget(self.caja_presets)

        self.caja_metricas = QWidget()
        self.caja_metricas.setObjectName("CajaMetricas")
        self.caja_metricas.setStyleSheet("QWidget#CajaMetricas { background: transparent; }")
        col_m = QVBoxLayout(self.caja_metricas)
        col_m.setContentsMargins(0, 0, 0, 0)
        col_m.setSpacing(6)
        self.barra_cpu = BarraMetrica("Procesador", "#5eb6ff")
        self.barra_ram = BarraMetrica("Memoria", "#8e7ce6")
        col_m.addWidget(self.barra_cpu)
        col_m.addWidget(self.barra_ram)
        self.caja_metricas.hide()
        raiz.addWidget(self.caja_metricas)

        self.caja_juego = QFrame()
        self.caja_juego.setObjectName("ObsSegment")
        fila_j = QHBoxLayout(self.caja_juego)
        fila_j.setContentsMargins(4, 4, 4, 4)
        fila_j.setSpacing(4)
        self.botones_juego = {}
        for etiqueta, valor in (("Automático", "auto"), ("Siempre activo", "manual"), ("Desactivado", "off")):
            b = QPushButton(etiqueta)
            b.setProperty("segmento", True)
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _, v=valor: self._aplicar_modo_juego(v))
            fila_j.addWidget(b, 1)
            self.botones_juego[valor] = b
        self.caja_juego.hide()
        raiz.addWidget(self.caja_juego)

        # Controles de acción (compatibles con island.controls / island.action_buttons)
        self.controls = QHBoxLayout()
        self.controls.setSpacing(7)
        raiz.addLayout(self.controls)

    def _aplicar_modo_juego(self, valor):
        selector = getattr(self.island, "selector_juego", None)
        if selector is not None:
            idx = selector.findData(valor)
            if idx >= 0:
                selector.setCurrentIndex(idx)
                self.island._elegir_modo_juego()

    def configurar_vista(self, clave):
        self.clave = clave
        self.tinte = QColor(COLORES_DETALLE.get(clave, "#5eb6ff"))
        self.detail_title.setText(clave)
        self.caja_presets.setVisible(clave == "Enfoque")
        self.caja_metricas.setVisible(clave == "Equipo")
        self.caja_juego.setVisible(clave == "Modo juego" and self.island.connected)
        if clave == "Enfoque":
            self.detail_text.setStyleSheet(
                "font: 700 24px 'Consolas', 'Segoe UI', monospace; color: #ffffff;"
            )
        else:
            self.detail_text.setStyleSheet("font-size: 12px; color: #c4c4d0;")
        self.refrescar()

    def refrescar(self):
        isla = self.island
        clave = self.clave
        if not clave:
            return
        acento = COLORES_DETALLE.get(clave, "#5eb6ff")
        fraccion = 1.0
        etiqueta_badge = ""
        color_badge = "rgba(255,255,255,0.08)"
        texto_badge = "#d4d4de"

        if clave == "Actividad":
            if isla.activity_summary in ("Trabajando", "En cola"):
                acento = "#e69f45"
                etiqueta_badge = isla.activity_summary.upper()
                color_badge = "rgba(230,159,69,0.20)"
                texto_badge = "#fbd198"
            elif isla.activity_summary == "Listo":
                acento = "#4fd18b"
                etiqueta_badge = "LISTO"
                color_badge = "rgba(79,209,139,0.20)"
                texto_badge = "#a8f7ca"
            else:
                etiqueta_badge = (isla.activity_summary or "En reposo").upper()
                color_badge = "rgba(94,182,255,0.16)"
                texto_badge = "#bce0ff"
        elif clave == "Enfoque":
            total = max(1, getattr(isla, "enfoque_total", 25 * 60))
            fraccion = isla.remaining / total
            etiqueta_badge = "EN CURSO" if isla.deadline else "LISTO"
            color_badge = "rgba(142,124,230,0.24)" if isla.deadline else "rgba(255,255,255,0.08)"
            texto_badge = "#d8ceff" if isla.deadline else "#b4b4c2"
            mins_actual = round(total / 60)
            for mins, boton in self.botones_enfoque.items():
                boton.setChecked(mins == mins_actual)
        elif clave == "Equipo":
            if isla.connected:
                cpu, ram = isla.metrics or (None, None)
            else:
                cpu, ram = 18, 42
            self.barra_cpu.actualizar(cpu)
            self.barra_ram.actualizar(ram)
            etiqueta_badge = "EN VIVO" if (isla.connected and isla.metrics) else "EQUIPO"
        elif clave == "Modo juego":
            acento = "#8e7ce6" if isla.quiet else "#68a4df"
            etiqueta_badge = "SILENCIO ACTIVO" if isla.quiet else "AVISOS ACTIVOS"
            color_badge = "rgba(142,124,230,0.24)" if isla.quiet else "rgba(79,209,139,0.16)"
            texto_badge = "#d9cfff" if isla.quiet else "#a8f7ca"
            if isla.connected:
                for val, boton in self.botones_juego.items():
                    boton.setChecked(val == isla.modo_juego)

        self.tinte = QColor(acento)
        self.insignia.configurar(clave, acento, fraccion)
        if etiqueta_badge:
            self.insignia_estado.setText(etiqueta_badge)
            self.insignia_estado.setStyleSheet(
                f"font: 600 10px 'Consolas', monospace; padding: 0px 8px; border-radius: 8px; "
                f"background: {color_badge}; color: {texto_badge};"
            )
            self.insignia_estado.show()
        else:
            self.insignia_estado.hide()
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        box = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        shape = QPainterPath()
        shape.addRoundedRect(box, 16, 16)
        p.setClipPath(shape)
        pintar_tarjeta_luz(p, shape, box, self.tinte, intensidad=0.82)
        p.setClipping(False)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QColor(255, 255, 255, 28))
        p.drawPath(shape)
